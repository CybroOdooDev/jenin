# -*- coding: utf-8 -*-
from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    is_material = fields.Boolean(string='Material')
    fabric_type_id = fields.Many2one(
        'textile.fabric.type',
        string='Fabric Type',
        help='Fabric type of this material.',
    )
