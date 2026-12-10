# -*- coding: utf-8 -*-
from odoo import fields, models


class MrpWorkcenter(models.Model):
    _inherit = 'mrp.workcenter'

    fabric_type_id = fields.Many2one(
        'textile.fabric.type',
        string='Fabric Type',
        help='Fabric type handled by this work center.',
    )
    max_capacity = fields.Float(
        string='Max Capacity',
        help='Maximum batch capacity handled at one time on this machine (m for weaving, kg for spinning). Leave 0 for no limit.',
    )
    is_batch_assignment_enabled = fields.Boolean(
        string='Batch Assignment Enabled',
        compute='_compute_is_batch_assignment_enabled',
    )

    def _compute_is_batch_assignment_enabled(self):
        param = (
            self.env['ir.config_parameter']
            .sudo()
            .search([('key', '=', 'textile_knitting.enable_batch_assignment')], limit=1)
        )
        enabled = str(param.value).lower() in ('true', '1') if param else False
        for wc in self:
            wc.is_batch_assignment_enabled = enabled
    equipment_line_ids = fields.One2many(
        'mrp.workcenter.equipment',
        'workcenter_id',
        string='Equipments',
    )
