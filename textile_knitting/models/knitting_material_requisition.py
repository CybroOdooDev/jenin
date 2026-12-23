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
#    This program is distributed in the hope it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo import api, fields, models
from odoo.exceptions import UserError


class KnittingMaterialRequisition(models.Model):
    _name = 'knitting.material.requisition'
    _description = 'Knitting Material Requisition Slip'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(
        string='Requisition No.',
        required=True,
        copy=False,
        readonly=True,
        default='New',
    )
    program_id = fields.Many2one(
        'knitting.program',
        string='Knitting Programme',
        ondelete='set null',
        copy=False,
        tracking=True,
    )
    request_date = fields.Date(
        default=fields.Date.context_today,
        required=True,
        tracking=True,
    )
    required_date = fields.Date(
        tracking=True,
    )
    requested_by = fields.Many2one(
        'res.users',
        default=lambda self: self.env.user,
        required=True,
        tracking=True,
    )
    approved_by = fields.Many2one(
        'res.users',
        readonly=True,
        copy=False,
        tracking=True,
    )
    company_id = fields.Many2one(
        'res.company',
        required=True,
        default=lambda self: self.env.company,
    )
    source_location_id = fields.Many2one(
        'stock.location',
        required=True,
        domain="[('usage', '=', 'internal')]",
        default=lambda self: self._default_source_location_id(),
    )
    dest_location_id = fields.Many2one(
        'stock.location',
        string='Destination Location',
        required=True,
        domain="[('usage', '=', 'internal')]",
        default=lambda self: self._default_dest_location_id(),
    )
    line_ids = fields.One2many(
        'knitting.material.requisition.line',
        'requisition_id',
        string='Requested Yarns',
        copy=True,
    )
    picking_id = fields.Many2one(
        'stock.picking',
        string='Material Transfer',
        readonly=True,
        copy=False,
    )
    purchase_order_ids = fields.One2many(
        'purchase.order',
        'knitting_requisition_id',
        string='Purchase Orders',
    )
    purchase_order_count = fields.Integer(
        string='Purchase Orders Count',
        compute='_compute_purchase_order_count',
    )
    has_shortage = fields.Boolean(
        string='Has Yarn Shortage',
        compute='_compute_has_shortage',
    )
    notes = fields.Text(string='Notes / Justification')
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('submitted', 'Submitted'),
            ('approved', 'Approved'),
            ('issued', 'Issued'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        default='draft',
        required=True,
        copy=False,
        tracking=True,
    )

    @api.model
    def _default_source_location_id(self):
        warehouse = self.env['stock.warehouse'].search(
            [('company_id', '=', self.env.company.id)], limit=1
        )
        return warehouse.lot_stock_id if warehouse else False

    @api.model
    def _default_dest_location_id(self):
        picking_type = self.env['stock.picking.type'].search([
            ('code', '=', 'mrp_operation'),
            ('company_id', '=', self.env.company.id),
        ], order='sequence, id', limit=1)
        if picking_type:
            loc = picking_type.default_location_src_id or picking_type.warehouse_id.lot_stock_id
            if loc:
                return loc
        return self._default_source_location_id()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('knitting.material.requisition') or 'New'
        return super().create(vals_list)

    def action_submit(self):
        for rec in self:
            if rec.state != 'draft':
                continue
            if not rec.line_ids:
                raise UserError(self.env._('Please add at least one yarn line before submitting.'))
            rec.state = 'submitted'

    def action_approve(self):
        for rec in self:
            if rec.state != 'submitted':
                continue
            rec.write({
                'state': 'approved',
                'approved_by': self.env.user.id,
            })

    def action_issue(self):
        for rec in self:
            if rec.state != 'approved':
                continue
            if not rec.line_ids:
                raise UserError(self.env._('No yarn lines to issue.'))
            if not rec.picking_id:
                warehouse = self.env['stock.warehouse'].search(
                    [('company_id', '=', rec.company_id.id)], limit=1
                )
                picking_type = warehouse.int_type_id if warehouse else False
                if not picking_type:
                    raise UserError(self.env._('No internal transfer operation type found for this company.'))
                move_vals = [
                    fields.Command.create({
                        'product_id': line.product_id.id,
                        'product_uom_qty': line.requested_qty,
                        'product_uom': line.uom_id.id,
                        'location_id': rec.source_location_id.id,
                        'location_dest_id': rec.dest_location_id.id,
                        'company_id': rec.company_id.id,
                    })
                    for line in rec.line_ids
                ]
                picking = self.env['stock.picking'].create({
                    'picking_type_id': picking_type.id,
                    'location_id': rec.source_location_id.id,
                    'location_dest_id': rec.dest_location_id.id,
                    'origin': rec.name,
                    'company_id': rec.company_id.id,
                    'move_ids': move_vals,
                })
                picking.action_confirm()
                picking.action_assign()
                rec.picking_id = picking.id
            rec.state = 'issued'

    def action_cancel(self):
        for rec in self:
            if rec.state == 'issued':
                raise UserError(self.env._('Cannot cancel an already issued Material Requisition Slip.'))
            rec.state = 'cancelled'

    def action_reset_draft(self):
        for rec in self:
            if rec.state == 'cancelled':
                rec.write({'state': 'draft', 'approved_by': False})

    @api.depends('purchase_order_ids')
    def _compute_purchase_order_count(self):
        for rec in self:
            rec.purchase_order_count = len(rec.purchase_order_ids)

    @api.depends('line_ids.shortage_qty')
    def _compute_has_shortage(self):
        for rec in self:
            rec.has_shortage = any(line.shortage_qty > 0 for line in rec.line_ids)

    def action_create_shortage_po(self):
        self.ensure_one()
        if self.state != 'approved':
            raise UserError(self.env._(
                'Material Requisition Slip must be Approved before creating shortage Purchase Orders.'
            ))
        shortage_lines = self.line_ids.filtered(lambda line: line.shortage_qty > 0)
        if not shortage_lines:
            raise UserError(self.env._('No yarn shortages found on this Material Requisition Slip.'))

        open_pos = self.purchase_order_ids.filtered(lambda po: po.state != 'cancel')
        if not open_pos and self.program_id:
            open_pos = self.program_id.purchase_order_ids.filtered(lambda po: po.state != 'cancel')
        if open_pos:
            return self._open_purchase_orders_action(open_pos)

        vendor_lines = {}
        missing_vendors = []
        for line in shortage_lines:
            seller = line.product_id.seller_ids[:1]
            if not seller:
                missing_vendors.append(line.product_id.display_name)
                continue
            vendor = seller.partner_id
            vendor_lines.setdefault(vendor, []).append((line, seller))

        if missing_vendors:
            raise UserError(self.env._(
                'Cannot create Purchase Order automatically because no vendor is configured on:\n- %(vendors)s',
                vendors='\n- '.join(missing_vendors),
            ))

        created_pos = self.env['purchase.order']
        for vendor, items in vendor_lines.items():
            po_line_cmds = []
            for line, seller in items:
                po_uom = line.uom_id or line.product_id.uom_id
                po_qty = line.shortage_qty
                if line.uom_id and po_uom and line.uom_id != po_uom:
                    po_qty = line.uom_id._compute_quantity(line.shortage_qty, po_uom, round=False)
                po_qty = po_uom.round(po_qty) if po_uom else po_qty
                po_line_cmds.append(fields.Command.create({
                    'product_id': line.product_id.id,
                    'name': line.product_id.display_name,
                    'product_qty': po_qty,
                    'product_uom_id': po_uom.id,
                    'price_unit': seller.price or line.product_id.standard_price,
                    'date_planned': fields.Datetime.now(),
                }))
            po = self.env['purchase.order'].create({
                'partner_id': vendor.id,
                'company_id': self.company_id.id,
                'origin': f'{self.name} (Shortage)',
                'knitting_requisition_id': self.id,
                'knitting_program_id': self.program_id.id if self.program_id else False,
                'is_material_po': True,
                'order_line': po_line_cmds,
            })
            created_pos |= po

        if created_pos:
            self.message_post(
                body=self.env._(
                    'Shortage Purchase Order(s) created: %(orders)s',
                    orders=', '.join(created_pos.mapped('name')),
                )
            )
        return self._open_purchase_orders_action(created_pos)

    def _open_purchase_orders_action(self, orders):
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._('Purchase Orders'),
            'res_model': 'purchase.order',
            'target': 'current',
        }
        if len(orders) == 1:
            action.update({'name': self.env._('Purchase Order'), 'view_mode': 'form', 'res_id': orders.id})
        else:
            action.update({'view_mode': 'list,form', 'domain': [('id', 'in', orders.ids)]})
        return action

    def action_view_purchase_orders(self):
        self.ensure_one()
        return self._open_purchase_orders_action(self.purchase_order_ids)

    def action_view_picking(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Material Transfer'),
            'res_model': 'stock.picking',
            'view_mode': 'form',
            'res_id': self.picking_id.id,
        }
