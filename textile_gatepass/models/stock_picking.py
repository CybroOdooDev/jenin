# -*- coding: utf-8 -*-
from odoo import _, fields, models
from odoo.exceptions import UserError


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    # NOTE: transporter_id, lr_no and vehicle_no are defined by textile_purchase
    # and are intentionally NOT redefined here.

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

    # ------------------------------------------------------------------
    # Printing rules
    # ------------------------------------------------------------------
    def _check_gatepass_printable(self):
        """Inward: any time after confirmation (the truck reaches the gate before
        the receipt is validated). Outward: only once the delivery is done."""
        self.ensure_one()
        if self.picking_type_code not in ('incoming', 'outgoing'):
            raise UserError(_('Gate passes are only issued for receipts and delivery orders.'))
        if self.state in ('draft', 'cancel'):
            raise UserError(_(
                'Transfer %s must be confirmed (and not cancelled) before a gate pass can be issued.',
                self.display_name,
            ))
        if self.picking_type_code == 'outgoing':
            if self.state != 'done':
                raise UserError(_(
                    'Validate delivery %s before issuing the outward gate pass.',
                    self.display_name,
                ))
            # Soft link to textile_quality: never let goods leave with open checks.
            if 'quality_check_todo' in self._fields and self.quality_check_todo:
                raise UserError(_(
                    'Delivery %s still has pending quality checks.',
                    self.display_name,
                ))

    def _stamp_gatepass(self):
        """Assign number/date on first print, count every print, log in chatter."""
        self.ensure_one()
        vals = {'gatepass_print_count': self.gatepass_print_count + 1}
        first_issue = not self.gatepass_no
        if first_issue:
            number = self.env['ir.sequence'].next_by_code('textile.gatepass')
            if not number:
                raise UserError(_('The gate pass sequence (code textile.gatepass) is not configured.'))
            vals.update({
                'gatepass_no': number,
                'gatepass_datetime': fields.Datetime.now(),
            })
        self.write(vals)
        if first_issue:
            self.message_post(body=_(
                'Gate pass %(no)s issued by %(user)s.',
                no=self.gatepass_no,
                user=self.env.user.display_name,
            ))
        else:
            self.message_post(body=_(
                'Gate pass %(no)s reprinted by %(user)s.',
                no=self.gatepass_no,
                user=self.env.user.display_name,
            ))

    def action_print_gatepass(self):
        self.ensure_one()
        self._check_gatepass_printable()
        self._stamp_gatepass()
        return self.env.ref('textile_gatepass.action_report_textile_gatepass').report_action(self)

    # ------------------------------------------------------------------
    # Report data
    # ------------------------------------------------------------------
    @staticmethod
    def _gatepass_uom(record):
        """UoM field name differs between Odoo versions; pick whichever exists."""
        for fname in ('product_uom_id', 'uom_id', 'product_uom'):
            if fname in record._fields and record[fname]:
                return record[fname]
        return record.product_id.uom_id

    def _get_gatepass_lines(self):
        """Lines for the slip: one per move line (with lot), plus moves that
        have no move line yet (e.g. unreserved quantities)."""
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
