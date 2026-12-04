from odoo import models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def button_validate(self):
        res = super().button_validate()
        self._create_warp_manufacturing_order()
        return res

    def _create_warp_manufacturing_order(self):
        if not self.env['textile.warp.planning']._is_create_mo_on_receipt_enabled():
            return
        plannings = self.env['textile.warp.planning']
        for picking in self:
            if picking.state != 'done':
                continue
            if picking.picking_type_code == 'incoming':
                purchase_orders = (
                    picking.purchase_id
                    | picking.move_ids.mapped('purchase_line_id.order_id')
                )
                for order in purchase_orders:
                    planning = order.warp_planning_id
                    if (
                        planning
                        and planning.state in ('draft', 'waiting_material')
                        and not planning.production_id
                    ):
                        plannings |= planning
            elif picking.picking_type_code == 'internal':
                moved_products = picking.move_ids.filtered(
                    lambda m: m.state == 'done'
                ).mapped('product_id')
                if moved_products:
                    plannings |= self.env['textile.warp.planning'].search([
                        ('state', '=', 'waiting_material'),
                        ('production_id', '=', False),
                        ('company_id', '=', picking.company_id.id),
                        ('line_ids.yarn_id', 'in', moved_products.ids),
                    ])

        for planning in plannings:
            if planning._get_yarn_shortages():
                continue
            production = planning._create_manufacturing_order()
            confirmed_pos = planning.purchase_ids.filtered(
                lambda po: po.state in ('purchase', 'done') and not po.production_id
            )
            if confirmed_pos:
                confirmed_pos.write({'production_id': production.id})
