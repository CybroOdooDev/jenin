from odoo import fields, models


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    production_planning_id = fields.Many2one(
        'textile.production.planning',
        string='Production Planning',
        copy=False,
        help='Production planning record from which this purchase order was generated.',
    )

    production_id = fields.Many2one(
        'mrp.production',
        string='Manufacturing Order',
        readonly=True,
        copy=False,
        help='Manufacturing order created when the yarn receipt for this purchase order is validated.',
    )

    production_count = fields.Integer(
        string='Manufacturing Order Count',
        compute='_compute_production_count',
        help='Number of manufacturing orders linked to this purchase order.',
    )

    def _compute_production_count(self):
        for order in self:
            order.production_count = 1 if order.production_id else 0

    def action_view_production(self):
        self.ensure_one()
        if not self.production_id:
            return
        return {
            'type': 'ir.actions.act_window',
            'name': 'Manufacturing Order',
            'res_model': 'mrp.production',
            'view_mode': 'form',
            'res_id': self.production_id.id,
            'target': 'current',
        }
