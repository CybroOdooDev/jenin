from odoo import models, fields


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    warp_planning_id = fields.Many2one(
        'textile.warp.planning',
        string='Warp Planning',
        copy=False
    )