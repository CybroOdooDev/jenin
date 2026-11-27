# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    is_material_po = fields.Boolean(
        string='Material Purchase',
        default=lambda self: bool(self.env.context.get('default_is_material_po')),
        copy=True,
        tracking=True,
        help='If enabled, restricts vendors to suppliers and products to textile materials, '
             'and routes receipts through the Quality Check Centre.',
    )
    broker_id = fields.Many2one(
        'res.partner',
        string='Broker',
        domain="[('is_broker', '=', True)]",
        check_company=True,
        tracking=True,
    )
    agent_id = fields.Many2one(
        'res.partner',
        string='Agent',
        domain="[('is_agent', '=', True)]",
        check_company=True,
        tracking=True,
    )
    transporter_id = fields.Many2one(
        'res.partner',
        string='Transporter',
        domain="[('is_transporter', '=', True)]",
        check_company=True,
        tracking=True,
    )
    material_qc_ids = fields.One2many(
        'textile.material.qc',
        'purchase_id',
        string='Quality Checks',
    )
    material_qc_count = fields.Integer(
        string='Quality Check Count',
        compute='_compute_material_qc_count',
    )

    @api.depends('material_qc_ids')
    def _compute_material_qc_count(self):
        for order in self:
            order.material_qc_count = len(order.material_qc_ids)

    @api.model
    def _get_material_picking_type(self, company_id):
        """Return the incoming Quality Check Centre picking type for the company."""
        Warehouse = self.env['stock.warehouse'].sudo()
        warehouse = Warehouse.search([('company_id', '=', company_id)], limit=1)
        if not warehouse:
            warehouse = Warehouse.search([], limit=1)
        if warehouse:
            warehouse._ensure_material_qc_setup()
            if warehouse.material_qc_in_type_id:
                return warehouse.material_qc_in_type_id
        return self._get_picking_type(company_id)

    @api.model
    def _default_picking_type(self):
        if self.env.context.get('default_is_material_po'):
            company_id = self.env.context.get('company_id') or self.env.company.id
            return self._get_material_picking_type(company_id)
        return super()._default_picking_type()

    @api.onchange('is_material_po', 'company_id')
    def _onchange_is_material_po_picking_type(self):
        for order in self:
            company_id = order.company_id.id or self.env.company.id
            if order.is_material_po:
                qc_type = order._get_material_picking_type(company_id)
                if qc_type:
                    order.picking_type_id = qc_type
            elif order.picking_type_id and order.picking_type_id == order.picking_type_id.warehouse_id.material_qc_in_type_id:
                order.picking_type_id = order._get_picking_type(company_id)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('is_material_po'):
                company_id = vals.get('company_id') or self.env.company.id
                qc_type = self._get_material_picking_type(company_id)
                if qc_type and (
                    not vals.get('picking_type_id')
                    or vals['picking_type_id'] == qc_type.warehouse_id.in_type_id.id
                ):
                    vals['picking_type_id'] = qc_type.id
        return super().create(vals_list)

    def _get_product_catalog_domain(self):
        domain = super()._get_product_catalog_domain()
        if self.is_material_po:
            domain &= Domain('is_material', '=', True)
        return domain

    def _validate_material_po_constraints(self):
        for order in self.filtered('is_material_po'):
            if order.partner_id and not order.partner_id.is_vendors:
                raise UserError(_(
                    'Vendor "%s" is not marked as a Supplier (Is Supplier) in Trade Partners.',
                    order.partner_id.display_name,
                ))
            non_materials = order.order_line.filtered(
                lambda l: not l.display_type and not l.is_downpayment and l.product_id and not l.product_id.is_material
            )
            if non_materials:
                raise UserError(_(
                    'Only products marked as Material can be purchased on Material Purchase Order %s (found: %s).',
                    order.name,
                    ', '.join(non_materials.mapped('product_id.display_name')),
                ))

    def button_confirm(self):
        self._validate_material_po_constraints()
        for order in self.filtered('is_material_po'):
            qc_type = order._get_material_picking_type(order.company_id.id)
            if (
                qc_type
                and (not order.picking_type_id or order.picking_type_id.code == 'incoming')
                and order.picking_type_id.default_location_dest_id != qc_type.default_location_dest_id
            ):
                order.picking_type_id = qc_type
        return super().button_confirm()

    def _create_picking(self):
        res = super()._create_picking()
        for order in self.filtered(lambda po: po.is_material_po and po.transporter_id):
            open_pickings = order.picking_ids.filtered(
                lambda p: p.state not in ('done', 'cancel') and not p.transporter_id
            )
            if open_pickings:
                open_pickings.write({'transporter_id': order.transporter_id.id})
        return res

    def action_view_material_qc(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('textile_purchase.textile_material_qc_action')
        qcs = self.material_qc_ids
        if len(qcs) == 1:
            action['views'] = [(self.env.ref('textile_purchase.textile_material_qc_view_form').id, 'form')]
            action['res_id'] = qcs.id
        else:
            action['domain'] = [('id', 'in', qcs.ids)]
        return action
