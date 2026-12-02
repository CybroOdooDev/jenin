from odoo import fields, models


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    warp_planning_id = fields.Many2one(
        'textile.warp.planning',
        string='Warp Planning',
        copy=False,
        help='Warp planning record from which this purchase order was generated.',
    )

    production_id = fields.Many2one(
        'mrp.production',
        string='Manufacturing Order',
        readonly=True,
        copy=False,
        help='Manufacturing order created when this purchase order is confirmed.',
    )

    production_count = fields.Integer(
        string='Manufacturing Order Count',
        compute='_compute_production_count',
        help='Number of manufacturing orders linked to this purchase order.',
    )

    def _compute_production_count(self):
        for order in self:
            order.production_count = 1 if order.production_id else 0

    def _create_warp_manufacturing_order(self):
        for order in self:
            planning = order.warp_planning_id
            if (
                not planning
                or order.state not in ('purchase', 'done')
                or order.production_id
                or planning.state == 'cancelled'
            ):
                continue

            active_pos = planning.purchase_ids.filtered(
                lambda po: po.state != 'cancel'
            )
            if active_pos.filtered(lambda po: po.state not in ('purchase', 'done')):
                continue

            production = planning._create_manufacturing_order()
            confirmed_pos = active_pos.filtered(
                lambda po: po.state in ('purchase', 'done') and not po.production_id
            )
            if confirmed_pos:
                confirmed_pos.write({'production_id': production.id})

    def button_confirm(self):
        res = super().button_confirm()
        self._create_warp_manufacturing_order()
        return res

    def button_approve(self, *args, **kwargs):
        res = super().button_approve(*args, **kwargs)
        self._create_warp_manufacturing_order()
        return res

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
