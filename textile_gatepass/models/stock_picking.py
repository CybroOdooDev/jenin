# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import fields, models
from odoo.exceptions import UserError


class StockPicking(models.Model):
    """Extend stock pickings with numbered gate passes and driver fields.

    Reuses transporter_id, lr_no, and vehicle_no defined by textile_base.
    """

    _inherit = 'stock.picking'

    gatepass_no = fields.Char(
        string='Gate Pass No.',
        readonly=True,
        copy=False,
        index=True,
        help='Assigned from the gate pass sequence the first time the pass is printed.',
    )
    gatepass_datetime = fields.Datetime(
        string='Gate Pass Date',
        readonly=True,
        copy=False,
        help='Date and time the gate pass was first issued. Reprints keep this value.',
    )
    gatepass_print_count = fields.Integer(
        string='Times Printed',
        readonly=True,
        copy=False,
    )
    vehicle_driver_name = fields.Char(string='Driver Name', copy=False, tracking=True)
    driver_contact_number = fields.Char(string='Driver Contact', copy=False, tracking=True)
    is_enable_order_line = fields.Boolean(
        string='Include Product Details',
        default=True,
        help='Print the product table on the gate pass.',
    )

    _gatepass_no_uniq = models.Constraint(
        'unique(gatepass_no)',
        'The gate pass number must be unique.',
    )

    def _check_gatepass_printable(self):
        """Validate inward and outward gate pass printing prerequisites.

        Inward transfers may print once confirmed; outward transfers must be
        validated and clear of pending quality checks when enabled.
        """
        self.ensure_one()
        if self.picking_type_code not in ('incoming', 'outgoing'):
            raise UserError(self.env._('Gate passes are only issued for receipts and delivery orders.'))
        if self.state in ('draft', 'cancel'):
            raise UserError(self.env._(
                'Transfer %(name)s must be confirmed (and not cancelled) before a gate pass can be issued.',
                name=self.display_name,
            ))
        if self.picking_type_code == 'outgoing':
            if self.state != 'done':
                raise UserError(self.env._(
                    'Validate delivery %(name)s before issuing the outward gate pass.',
                    name=self.display_name,
                ))
            if 'quality_check_todo' in self._fields and self.quality_check_todo:
                raise UserError(self.env._(
                    'Delivery %(name)s still has pending quality checks.',
                    name=self.display_name,
                ))

    def _stamp_gatepass(self):
        """Assign gate pass number and timestamp once and log every print."""
        self.ensure_one()
        vals = {'gatepass_print_count': self.gatepass_print_count + 1}
        first_issue = not self.gatepass_no
        if first_issue:
            number = self.env['ir.sequence'].next_by_code('textile.gatepass')
            if not number:
                raise UserError(self.env._(
                    'The gate pass sequence (code textile.gatepass) is not configured.',
                ))
            vals.update({
                'gatepass_no': number,
                'gatepass_datetime': fields.Datetime.now(),
            })
        self.write(vals)
        if first_issue:
            self.message_post(body=self.env._(
                'Gate pass %(no)s issued by %(user)s.',
                no=self.gatepass_no,
                user=self.env.user.display_name,
            ))
        else:
            self.message_post(body=self.env._(
                'Gate pass %(no)s reprinted by %(user)s.',
                no=self.gatepass_no,
                user=self.env.user.display_name,
            ))

    def action_print_gatepass(self):
        """Validate, stamp, and return the A5 gate pass PDF report action."""
        self.ensure_one()
        self._check_gatepass_printable()
        self._stamp_gatepass()
        return self.env.ref('textile_gatepass.action_report_textile_gatepass').report_action(
            self,
            config=False,
        )

    @staticmethod
    def _gatepass_uom(record):
        """Return the available UoM record from a move or move line."""
        for fname in ('product_uom_id', 'uom_id', 'product_uom'):
            if fname in record._fields and record[fname]:
                return record[fname]
        return record.product_id.uom_id

    def _get_gatepass_party_name(self):
        """Return the commercial partner name plus delivery contact if any."""
        self.ensure_one()
        partner = self.partner_id
        company = partner.commercial_partner_id
        names = [company.name]
        if partner != company:
            names.append(partner.name)
        return ', '.join(name for name in names if name)

    def _get_gatepass_lines(self):
        """Build slip product rows from move lines and unreserved moves."""
        self.ensure_one()
        lines = []
        move_lines = self.move_line_ids.filtered(lambda ml: ml.quantity)
        for ml in move_lines:
            secondary_uom = ml.secondary_uom_id if 'secondary_uom_id' in ml._fields else False
            secondary_qty = ml.secondary_quantity if secondary_uom else 0.0
            lines.append({
                'product': ml.product_id.display_name,
                'lot': ml.lot_id.name or ml.lot_name or '',
                'qty': ml.quantity,
                'uom': self._gatepass_uom(ml).name,
                'secondary_qty': secondary_qty,
                'secondary_uom': secondary_uom.name if secondary_uom else '',
            })
        covered_moves = move_lines.mapped('move_id')
        for move in self.move_ids.filtered(lambda m: m.state != 'cancel' and m not in covered_moves):
            lines.append({
                'product': move.product_id.display_name,
                'lot': '',
                'qty': move.product_uom_qty,
                'uom': self._gatepass_uom(move).name,
                'secondary_qty': 0.0,
                'secondary_uom': '',
            })
        return lines
