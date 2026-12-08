# -*- coding: utf-8 -*-
from odoo import fields, models


class MrpWorkcenter(models.Model):
    _inherit = 'mrp.workcenter'

    fabric_type_id = fields.Many2one(
        'textile.fabric.type',
        string='Fabric Type',
        help='Fabric type handled by this work center.',
    )
    equipment_line_ids = fields.One2many(
        'mrp.workcenter.equipment',
        'workcenter_id',
        string='Equipments',
    )
