# -*- coding: utf-8 -*-
from odoo import fields, models


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    is_material_po = fields.Boolean(
        related='order_id.is_material_po',
        string='Is Material PO',
    )
    material_type = fields.Selection(
        related='product_id.product_tmpl_id.material_type',
        string='Material Type',
        readonly=True,
    )
    shade_lot_ref = fields.Char(
        string='Shade / Lot Ref',
        help='Expected dye shade or vendor lot reference for this material line.',
    )

