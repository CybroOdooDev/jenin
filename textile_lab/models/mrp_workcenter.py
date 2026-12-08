# -*- coding: utf-8 -*-
from odoo import fields, models


class MrpWorkcenter(models.Model):
    _inherit = 'mrp.workcenter'

    machine_type = fields.Selection(
        [('jet', 'Jet'), ('soft_flow', 'Soft Flow'), ('winch', 'Winch'), ('package', 'Package'),
         ('other', 'Other')], string='Dyeing Machine Type')
