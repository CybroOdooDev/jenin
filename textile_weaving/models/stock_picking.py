from odoo import models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _action_done(self):
        res = super()._action_done()
        self._create_production_manufacturing_order()
        return res

    def _get_origin_production_plannings(self):
        """Trace origin stock moves back to purchase orders linked to production plans."""
        plannings = self.env['textile.production.planning']
        visited = set()
        moves = self.move_ids
        while moves:
            moves = moves.filtered(lambda m: m.id not in visited)
            if not moves:
                break
            visited.update(moves.ids)
            purchase_orders = (
                moves.mapped('purchase_line_id.order_id')
                | moves.mapped('picking_id.purchase_id')
            )
            plannings |= purchase_orders.mapped('production_planning_id')
            moves = moves.mapped('move_orig_ids')
        return plannings

    def _create_production_manufacturing_order(self):
        if not self.env['textile.production.planning']._is_create_mo_on_receipt_enabled():
            return
        req_enabled = self.env['textile.material.requisition']._is_material_requisition_enabled()
        allowed_states = ('waiting_material',) if req_enabled else ('draft', 'waiting_material')
        plannings = self.env['textile.production.planning']
        for picking in self:
            if picking.state != 'done':
                continue
            if picking.picking_type_code == 'incoming':
                purchase_orders = (
                    picking.purchase_id
                    | picking.move_ids.mapped('purchase_line_id.order_id')
                )
                for order in purchase_orders:
                    planning = order.production_planning_id
                    if (
                        planning
                        and planning.state in allowed_states
                        and not planning.production_id
                    ):
                        plannings |= planning
            elif picking.picking_type_code == 'internal':
                origin_plannings = picking._get_origin_production_plannings().filtered(
                    lambda p: (
                        p.state in allowed_states
                        and not p.production_id
                    )
                )
                plannings |= origin_plannings

                moved_products = picking.move_ids.filtered(
                    lambda m: m.state == 'done'
                ).mapped('product_id')
                if moved_products:
                    plannings |= self.env['textile.production.planning'].search([
                        ('state', '=', 'waiting_material'),
                        ('production_id', '=', False),
                        ('company_id', '=', picking.company_id.id),
                        '|',
                        '|',
                        ('line_ids.yarn_id', 'in', moved_products.ids),
                        ('weft_line_ids.yarn_id', 'in', moved_products.ids),
                        ('sizing_line_ids.product_id', 'in', moved_products.ids),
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
