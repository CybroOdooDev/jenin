# -*- coding: utf-8 -*-
from odoo import fields, models


class StockMove(models.Model):
    _inherit = 'stock.move'

    dye_recipe_qty = fields.Float(
        string='Recipe Quantity', digits='Product Unit', copy=False,
        help="Quantity planned from the recipe. Anything above it is a shade addition.")
