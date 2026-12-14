# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class MrpWorkcenter(models.Model):
    _inherit = 'mrp.workcenter'

    fabric_type_id = fields.Many2one(
        'textile.fabric.type',
        string='Fabric Type',
        help='Fabric type handled by this work center.',
    )
    batch_capacity = fields.Float(
        string='Batch Capacity',
        default=0.0,
        help='Maximum batch size / capacity handled at one time on this work center (0 = no limit).',
    )
    is_batch_assignment_enabled = fields.Boolean(
        compute='_compute_is_batch_assignment_enabled',
    )
    equipment_line_ids = fields.One2many(
        'mrp.workcenter.equipment',
        'workcenter_id',
        string='Equipments',
    )

    def _compute_is_batch_assignment_enabled(self):
        enabled = self.env['ir.config_parameter'].sudo().get_bool('textile_knitting.enable_batch_assignment')
        for wc in self:
            wc.is_batch_assignment_enabled = enabled

    @api.constrains('batch_capacity')
    def _check_batch_capacity(self):
        for wc in self:
            if wc.batch_capacity < 0:
                raise ValidationError(_('Batch capacity cannot be negative.'))
