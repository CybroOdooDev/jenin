# -*- coding: utf-8 -*-
from odoo import _, api, fields, models


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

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
        warehouse = self.env['stock.warehouse'].sudo().search(
            [('company_id', '=', company_id)],
            order='sequence, id',
            limit=1,
        )
        if not warehouse:
            return False
        if not warehouse.material_qc_in_type_id or not warehouse.material_qc_location_id:
            warehouse._ensure_material_qc_setup()
        return warehouse.material_qc_in_type_id

    @api.model
    def _resolve_material_qc_picking_type(self, picking_type_id, company_id):
        """Return QC receipt type when a Material PO has no type or uses standard incoming."""
        if picking_type_id:
            chosen_type = self.env['stock.picking.type'].browse(picking_type_id)
            warehouse = chosen_type.warehouse_id
            if warehouse and chosen_type == warehouse.in_type_id:
                if not warehouse.material_qc_in_type_id or not warehouse.material_qc_location_id:
                    warehouse.sudo()._ensure_material_qc_setup()
                return warehouse.material_qc_in_type_id
            return False
        return self._get_material_picking_type(company_id)

    @api.model
    def _get_picking_type(self, company_id):
        if (self and self[:1].is_material_po) or (
            not self and self.env.context.get('default_is_material_po')
        ):
            qc_type = self._get_material_picking_type(company_id)
            if qc_type:
                return qc_type
        return super()._get_picking_type(company_id)

    @api.model
    def _default_picking_type(self):
        company_id = (
            self.env.context.get('company_id')
            or self.env.context.get('default_company_id')
            or self.env.company.id
        )
        return self._get_picking_type(company_id)

    @api.onchange('is_material_po', 'company_id')
    def _onchange_is_material_po_picking_type(self):
        for order in self:
            company = order.company_id or self.env.company
            if order.is_material_po:
                qc_type = order._get_material_picking_type(company.id)
                if qc_type:
                    order.picking_type_id = qc_type
            elif (
                order.picking_type_id
                and order.picking_type_id == order.picking_type_id.warehouse_id.material_qc_in_type_id
            ):
                order.picking_type_id = super(PurchaseOrder, order)._get_picking_type(company.id)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('is_material_po'):
                company_id = vals.get('company_id') or self.env.company.id
                qc_type = self._resolve_material_qc_picking_type(
                    vals.get('picking_type_id'),
                    company_id,
                )
                if qc_type:
                    vals['picking_type_id'] = qc_type.id
        return super().create(vals_list)

    def button_confirm(self):
        for order in self.filtered('is_material_po'):
            qc_type = order._resolve_material_qc_picking_type(
                order.picking_type_id.id,
                order.company_id.id,
            )
            if qc_type:
                order.picking_type_id = qc_type
        return super().button_confirm()

    def action_view_material_qc(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id(
            'textile_quality.textile_material_qc_action'
        )
        action['domain'] = [('id', 'in', self.material_qc_ids.ids)]
        if len(self.material_qc_ids) == 1:
            action['views'] = [
                (self.env.ref('textile_quality.textile_material_qc_view_form').id, 'form')
            ]
            action['res_id'] = self.material_qc_ids.id
        return action

