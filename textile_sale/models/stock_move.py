# -*- coding: utf-8 -*-
from odoo import fields, models


class StockMove(models.Model):
    _inherit = 'stock.move'

    textile_shade = fields.Char(related='sale_line_id.textile_shade', string='Shade')
    textile_gsm = fields.Float(related='sale_line_id.textile_gsm', string='GSM')
    textile_width = fields.Float(related='sale_line_id.textile_width', string='Width (in)')

    def _get_new_picking_values(self):
        """Carry the order's transporter to every delivery created for it."""
        vals = super()._get_new_picking_values()
        if self.picking_type_id.code == 'outgoing':
            transporter = self.sale_line_id.order_id.transporter_id
            if len(transporter) == 1:
                vals['transporter_id'] = transporter.id
        return vals
