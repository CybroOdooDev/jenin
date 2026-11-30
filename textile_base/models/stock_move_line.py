# -*- coding: utf-8 -*-
from odoo import api, fields, models


class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    secondary_uom_id = fields.Many2one(related='product_id.secondary_uom_id', string='Secondary Unit')
    secondary_quantity = fields.Float(
        string='Secondary Qty', digits='Product Unit', copy=False,
        compute='_compute_secondary_quantity', store=True, readonly=False,
        help="Quantity in the secondary unit. Computed from the lot or product factor; "
             "enter the measured value (e.g. metres on the roll) to override it.")

    @api.depends('quantity_product_uom', 'lot_id.secondary_factor',
                 'product_id.secondary_factor', 'product_id.secondary_uom_id')
    def _compute_secondary_quantity(self):
        for line in self:
            if not line.product_id.secondary_uom_id:
                line.secondary_quantity = 0.0
                continue
            factor = line.lot_id.secondary_factor or line.product_id.secondary_factor
            line.secondary_quantity = line.quantity_product_uom * factor

    def _action_done(self):
        # Read the entered values first: assigning the lot during validation
        # recomputes secondary_quantity from the factor and would drop an override.
        entered = {
            line.id: (line.secondary_quantity, line.quantity_product_uom)
            for line in self if line.secondary_uom_id
        }
        res = super()._action_done()
        # A lot received with a measured secondary quantity and no factor yet
        # keeps its own conversion (e.g. the real metres per kg of that roll).
        for line in self.exists():
            lot = line.lot_id
            secondary_qty, main_qty = entered.get(line.id, (0.0, 0.0))
            if lot and not lot.secondary_factor and secondary_qty and main_qty:
                lot.secondary_factor = secondary_qty / main_qty
        return res
