from odoo import fields, models


class KnittingBreakReason(models.Model):
    _name = 'knitting.break.reason'
    _description = 'Knitting Machine Break Reason'
    _order = 'name'

    name = fields.Char(string='Reason', required=True, translate=True)
    code = fields.Char(string='Code')
    active = fields.Boolean(default=True)
