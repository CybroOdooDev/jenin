# -*- coding: utf-8 -*-
from odoo import api, fields, models


class StockLot(models.Model):
    _inherit = 'stock.lot'

    secondary_uom_id = fields.Many2one(related='product_id.secondary_uom_id', string='Secondary Unit')
    secondary_factor = fields.Float(
        string='Secondary per Main Unit', digits=(16, 6),
        help="Measured quantity in the secondary unit for 1 main unit of this lot "
             "(e.g. metres per kg of this roll). Leave 0 to use the product default.")
    secondary_qty = fields.Float(
        string='On Hand (Secondary)', digits='Product Unit', compute='_compute_secondary_qty')

    @api.depends('quant_ids.secondary_quantity', 'quant_ids.location_id.usage')
    def _compute_secondary_qty(self):
        for lot in self:
            quants = lot.quant_ids.filtered(lambda q: q.location_id.usage == 'internal')
            lot.secondary_qty = sum(quants.mapped('secondary_quantity'))
