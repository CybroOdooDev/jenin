# -*- coding: utf-8 -*-
from odoo import fields, models


class EquipmentRecurringType(models.Model):
    _name = 'equipment.recurring.type'
    _description = 'Equipment Recurring Activity Type'
    _order = 'name'

    name = fields.Char(string='Recurring Name', required=True, translate=True)
    active = fields.Boolean(default=True)
    description = fields.Text(string='Description')
