from odoo import fields, models


class KnittingKnitStructure(models.Model):
    _name = 'knitting.knit.structure'
    _description = 'Knitting Knit Structure'
    _order = 'name'

    name = fields.Char(string='Knit Structure', required=True, translate=True)
    code = fields.Char(string='Code')
    active = fields.Boolean(default=True)
