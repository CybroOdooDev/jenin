# -*- coding: utf-8 -*-
from odoo import _, api, fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    transporter_id = fields.Many2one(
        'res.partner',
        string='Transporter',
        domain="[('is_transporter', '=', True)]",
        check_company=True,
        tracking=True,
    )
    lr_no = fields.Char(string='LR / GR No.', copy=False, tracking=True)
    vehicle_no = fields.Char(string='Vehicle No.', copy=False, tracking=True)
    material_qc_ids = fields.One2many(
        'textile.material.qc',
        'picking_id',
        string='Quality Checks',
    )
    material_qc_count = fields.Integer(
        string='Quality Check Count',
        compute='_compute_material_qc_count',
    )
    is_material_qc_receipt = fields.Boolean(
        string='Is Material QC Receipt',
        compute='_compute_is_material_qc_receipt',
        store=True,
    )

    @api.depends('material_qc_ids')
    def _compute_material_qc_count(self):
        for picking in self:
            picking.material_qc_count = len(picking.material_qc_ids)

    @api.depends(
        'picking_type_id.code',
        'picking_type_id.warehouse_id.material_qc_location_id',
        'location_dest_id',
        'purchase_id.is_material_po',
    )
    def _compute_is_material_qc_receipt(self):
        for picking in self:
            qc_loc = picking.picking_type_id.warehouse_id.material_qc_location_id
            picking.is_material_qc_receipt = bool(
                picking.picking_type_code == 'incoming'
                and (
                    picking.purchase_id.is_material_po
                    or (qc_loc and picking.location_dest_id == qc_loc)
                )
            )

    def _action_done(self):
        res = super()._action_done()
        MaterialQC = self.env['textile.material.qc'].sudo()
        for picking in self:
            if (
                picking.state == 'done'
                and picking.is_material_qc_receipt
                and not picking.material_qc_ids
                and picking.move_ids.filtered(lambda m: m.state == 'done' and not m.uom_id.is_zero(m.quantity))
            ):
                qc = MaterialQC._create_from_picking(picking)
                if qc:
                    picking.message_post(
                        body=_(
                            'Material Quality Check %s created for items received in Quality Check Centre.',
                            qc._get_html_link(),
                        )
                    )
                    if picking.purchase_id:
                        picking.purchase_id.message_post(
                            body=_(
                                'Material received into Quality Check Centre (%s). Quality Check %s is pending.',
                                picking._get_html_link(),
                                qc._get_html_link(),
                            )
                        )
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

