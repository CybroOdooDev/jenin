# -*- coding: utf-8 -*-
from odoo import fields, models


class StockLot(models.Model):
    _inherit = 'stock.lot'

    shade_id = fields.Many2one('textile.shade', string='Shade')
