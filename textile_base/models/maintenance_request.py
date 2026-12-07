# -*- coding: utf-8 -*-
from odoo import fields, models


class MaintenanceRequest(models.Model):
    _inherit = 'maintenance.request'

    asset_no = fields.Char(
        related='equipment_id.asset_no',
        string='Asset No',
        store=True,
        readonly=True,
    )
    recurring_schedule_id = fields.Many2one(
        'equipment.recurring.schedule',
        string='Recurring Schedule',
        readonly=True,
        copy=False,
    )
    recurring_type_id = fields.Many2one(
        'equipment.recurring.type',
        string='Recurring Type',
    )
