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


class TextileMaterialRequisition(models.Model):
    _name = 'textile.material.requisition'
    _description = 'Material Requisition Slip'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(
        string='Requisition No.',
        required=True,
        copy=False,
        readonly=True,
        default='New',
        help='Unique reference for the material requisition slip.',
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

    production_planning_id = fields.Many2one(
        'textile.production.planning',
        string='Weaving Planning',
        ondelete='set null',
        copy=False,
        tracking=True,
    )

    production_id = fields.Many2one(
        'mrp.production',
        string='Weaving Order',
        ondelete='set null',
        copy=False,
        tracking=True,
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
        'textile.material.requisition.line',
        'requisition_id',
        string='Requested Materials',
        copy=True,
    )

    picking_ids = fields.One2many(
        'stock.picking',
        'material_requisition_id',
        string='Internal Transfers',
        readonly=True,
    )

    picking_count = fields.Integer(
        string='Transfers',
        compute='_compute_counts',
    )

    purchase_ids = fields.One2many(
        'purchase.order',
        'material_requisition_id',
        string='Purchase Orders',
        readonly=True,
    )

    purchase_count = fields.Integer(
        string='Purchase Orders',
        compute='_compute_counts',
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('approved', 'Approved'),
        ('issued', 'Issued'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', tracking=True)

    notes = fields.Text(string='Notes / Remarks')

    @api.model
    def _is_material_requisition_enabled(self):
        param = (
            self.env['ir.config_parameter']
            .sudo()
            .search([('key', '=', 'textile_base.enable_material_requisition')], limit=1)
        )
        return str(param.value).lower() in ('true', '1') if param else False

    @api.model
    def _check_feature_enabled(self):
        if not self._is_material_requisition_enabled():
            raise UserError(self.env._(
                "Material Requisition Slips are currently disabled. "
                "Enable 'Material Requisition Slips' under Textile Management → Configuration → Settings."
            ))

    @api.model
    def _default_source_location_id(self):
        warehouse = self.env['stock.warehouse'].search([
            ('company_id', '=', self.env.company.id),
        ], order='sequence, id', limit=1)
        return warehouse.lot_stock_id.id if warehouse else False

    @api.model
    def _default_dest_location_id(self):
        picking_type = self.env['stock.picking.type'].search([
            ('code', '=', 'mrp_operation'),
            ('company_id', '=', self.env.company.id),
        ], order='sequence, id', limit=1)
        if picking_type:
            loc = picking_type.default_location_src_id or picking_type.warehouse_id.lot_stock_id
            if loc:
                return loc.id
        return self._default_source_location_id()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'textile.material.requisition'
                ) or 'New'
        return super().create(vals_list)

    @api.depends('picking_ids', 'purchase_ids')
    def _compute_counts(self):
        for rec in self:
            rec.picking_count = len(rec.picking_ids)
            rec.purchase_count = len(rec.purchase_ids)

    @staticmethod
    def _get_uom_field_name(env, model_name):
        model_fields = env[model_name]._fields
        for field_name in ('uom_id', 'product_uom_id', 'product_uom'):
            if field_name in model_fields:
                return field_name
        return None

    def action_submit(self):
        self._check_feature_enabled()
        for rec in self:
            if not rec.line_ids:
                raise UserError(self.env._("Please add at least one material line before submitting."))
            for line in rec.line_ids:
                if line.requested_qty <= 0:
                    raise UserError(self.env._(
                        "Requested quantity must be greater than zero for '%s'.",
                        line.product_id.display_name,
                    ))
            rec.state = 'submitted'

    def action_approve(self):
        self._check_feature_enabled()
        for rec in self:
            rec.write({
                'approved_by': self.env.user.id,
                'state': 'approved',
            })

    def action_issue_materials(self):
        """Create an internal stock.picking for available quantities from Source to Destination."""
        self._check_feature_enabled()
        for rec in self:
            if rec.state not in ('approved', 'issued'):
                raise UserError(self.env._("Requisition '%s' must be Approved before issuing materials.", rec.name))

            if rec.source_location_id == rec.dest_location_id:
                raise UserError(self.env._(
                    "Source Location and Destination Location are identical (%s). "
                    "Please select a different Destination Location (e.g., Pre-Production or Production).",
                    rec.source_location_id.display_name,
                ))

            transfer_type = self.env['stock.picking.type'].search([
                ('code', '=', 'internal'),
                ('company_id', '=', rec.company_id.id),
            ], order='sequence, id', limit=1)
            if not transfer_type:
                raise UserError(self.env._(
                    "No Internal Transfer operation type found for company '%s'.",
                    rec.company_id.name,
                ))

            move_uom_field = self._get_uom_field_name(self.env, 'stock.move')
            move_commands = []
            lines_to_update = []
            for line in rec.line_ids:
                remaining = line.requested_qty - line.issued_qty
                if line.product_id.uom_id.compare(remaining, 0.0) <= 0:
                    continue
                qty_to_issue = min(remaining, max(0.0, line.available_qty))
                if line.product_id.uom_id.compare(qty_to_issue, 0.0) <= 0:
                    continue
                move_vals = {
                    'product_id': line.product_id.id,
                    'product_uom_qty': qty_to_issue,
                    'location_id': rec.source_location_id.id,
                    'location_dest_id': rec.dest_location_id.id,
                    'company_id': rec.company_id.id,
                    'origin': rec.name,
                }
                if move_uom_field:
                    move_vals[move_uom_field] = line.uom_id.id
                if 'name' in self.env['stock.move']._fields:
                    move_vals['name'] = line.description or line.product_id.display_name
                move_commands.append(fields.Command.create(move_vals))
                lines_to_update.append((line, qty_to_issue))

            if not move_commands:
                raise UserError(self.env._(
                    "No available stock in '%s' for the remaining requested quantities.",
                    rec.source_location_id.display_name,
                ))

            picking = self.env['stock.picking'].create({
                'picking_type_id': transfer_type.id,
                'location_id': rec.source_location_id.id,
                'location_dest_id': rec.dest_location_id.id,
                'company_id': rec.company_id.id,
                'origin': rec.name,
                'material_requisition_id': rec.id,
                'move_ids': move_commands,
            })
            picking.action_confirm()
            picking.action_assign()

            for line, qty in lines_to_update:
                line.issued_qty += qty

            if all(
                line.product_id.uom_id.compare(
                    line.requested_qty - line.issued_qty, 0.0
                ) <= 0
                for line in rec.line_ids
            ):
                rec.state = 'issued'

            return {
                'type': 'ir.actions.act_window',
                'name': self.env._('Material Issue Transfer'),
                'res_model': 'stock.picking',
                'view_mode': 'form',
                'res_id': picking.id,
                'target': 'current',
            }

    def action_create_purchase_order(self):
        """Create standard material POs for quantities not yet available or issued."""
        self._check_feature_enabled()
        for rec in self:
            if rec.state not in ('approved', 'issued'):
                raise UserError(self.env._(
                    "Requisition '%s' must be Approved before creating Purchase Orders.",
                    rec.name,
                ))

            seller_uom_field = self._get_uom_field_name(self.env, 'product.supplierinfo')
            po_uom_field = self._get_uom_field_name(self.env, 'purchase.order.line')
            vendor_orders = {}

            for line in rec.line_ids:
                shortage = line.requested_qty - line.issued_qty - max(0.0, line.available_qty)
                if line.product_id.uom_id.compare(shortage, 0.0) <= 0:
                    continue
                seller = line.product_id.seller_ids.filtered(
                    lambda s: not s.company_id or s.company_id == rec.company_id
                )[:1]
                if not seller:
                    raise UserError(self.env._("No vendor configured for material: %s", line.product_id.display_name))
                po_uom = (seller[seller_uom_field] if seller_uom_field else False) or line.product_id.uom_id
                po_qty = line.product_id.uom_id._compute_quantity(
                    shortage, po_uom, rounding_method='UP'
                )
                vendor_orders.setdefault(seller.partner_id, []).append({
                    'product': line.product_id,
                    'quantity': po_qty,
                    'uom_id': po_uom.id,
                    'price': seller.price,
                })

            if not vendor_orders:
                raise UserError(self.env._("All requested quantities are already available or issued."))

            created_pos = self.env['purchase.order']
            for vendor, lines in vendor_orders.items():
                order_lines = []
                for item in lines:
                    line_vals = {
                        'product_id': item['product'].id,
                        'name': item['product'].display_name,
                        'product_qty': item['quantity'],
                        'price_unit': item['price'],
                    }
                    if po_uom_field:
                        line_vals[po_uom_field] = item['uom_id']
                    order_lines.append(fields.Command.create(line_vals))

                po_vals = {
                    'partner_id': vendor.id,
                    'company_id': rec.company_id.id,
                    'origin': rec.name,
                    'material_requisition_id': rec.id,
                    'order_line': order_lines,
                }
                if rec.production_planning_id:
                    po_vals['production_planning_id'] = rec.production_planning_id.id
                if 'is_material_po' in self.env['purchase.order']._fields:
                    po_vals['is_material_po'] = True
                if rec.required_date:
                    po_vals['date_planned'] = fields.Datetime.to_datetime(rec.required_date)
                created_pos |= self.env['purchase.order'].create(po_vals)

            if len(created_pos) == 1:
                return {
                    'type': 'ir.actions.act_window',
                    'name': self.env._('Purchase Order'),
                    'res_model': 'purchase.order',
                    'view_mode': 'form',
                    'res_id': created_pos.id,
                    'target': 'current',
                }
            return {
                'type': 'ir.actions.act_window',
                'name': self.env._('Purchase Orders'),
                'res_model': 'purchase.order',
                'view_mode': 'list,form',
                'domain': [('id', 'in', created_pos.ids)],
                'target': 'current',
            }

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset_to_draft(self):
        self.write({'state': 'draft', 'approved_by': False})

    def action_print_slip(self):
        self.ensure_one()
        return self.env.ref(
            'textile_weaving.action_report_material_requisition_slip'
        ).report_action(self)

    def action_view_pickings(self):
        self.ensure_one()
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._('Internal Transfers'),
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.picking_ids.ids)],
        }
        if len(self.picking_ids) == 1:
            action['view_mode'] = 'form'
            action['res_id'] = self.picking_ids.id
        return action

    def action_view_purchases(self):
        self.ensure_one()
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._('Purchase Orders'),
            'res_model': 'purchase.order',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.purchase_ids.ids)],
        }
        if len(self.purchase_ids) == 1:
            action['view_mode'] = 'form'
            action['res_id'] = self.purchase_ids.id
        return action


class TextileMaterialRequisitionLine(models.Model):
    _name = 'textile.material.requisition.line'
    _description = 'Material Requisition Line'

    requisition_id = fields.Many2one(
        'textile.material.requisition',
        required=True,
        ondelete='cascade',
    )

    product_id = fields.Many2one(
        'product.product',
        string='Material',
        required=True,
        domain=[('is_material', '=', True)],
        context={'default_is_material': True},
    )

    description = fields.Char()

    requested_qty = fields.Float(
        required=True,
        default=1.0,
    )

    available_qty = fields.Float(
        compute='_compute_available_qty',
    )

    issued_qty = fields.Float(
        default=0.0,
        readonly=True,
        copy=False,
    )

    uom_id = fields.Many2one(
        'uom.uom',
        string='UoM',
        related='product_id.uom_id',
        readonly=True,
    )

    remarks = fields.Char()

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id:
            self.description = self.product_id.display_name

    @api.depends('product_id', 'requisition_id.source_location_id', 'requisition_id.company_id')
    def _compute_available_qty(self):
        for line in self:
            if not line.product_id:
                line.available_qty = 0.0
                continue
            company = line.requisition_id.company_id or self.env.company
            prod = line.product_id.with_company(company)
            if line.requisition_id.source_location_id:
                prod = prod.with_context(location=line.requisition_id.source_location_id.id)
            line.available_qty = prod.free_qty
