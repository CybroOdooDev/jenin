from odoo import models, fields


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    warp_planning_id = fields.Many2one(
        'textile.warp.planning',
        string='Warp Planning',
    )