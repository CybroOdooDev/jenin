# -*- coding: utf-8 -*-
from odoo import api, fields, models


class StockQuant(models.Model):
    _inherit = 'stock.quant'

    secondary_uom_id = fields.Many2one(related='product_id.secondary_uom_id', string='Secondary Unit')
    secondary_quantity = fields.Float(
        string='On Hand (Secondary)', digits='Product Unit',
        compute='_compute_secondary_quantity', store=True)

    @api.depends('quantity', 'lot_id.secondary_factor', 'product_id.secondary_factor',
                 'product_id.secondary_uom_id')
    def _compute_secondary_quantity(self):
        for quant in self:
            if not quant.product_id.secondary_uom_id:
                quant.secondary_quantity = 0.0
                continue
            factor = quant.lot_id.secondary_factor or quant.product_id.secondary_factor
            quant.secondary_quantity = quant.quantity * factor
