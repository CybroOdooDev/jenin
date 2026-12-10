from odoo import models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _action_done(self):
        res = super()._action_done()
        self._create_spinning_manufacturing_order()
        return res

    def _get_origin_spinning_plans(self):
        """Trace origin stock moves back to purchase orders linked to spinning plans."""
        plans = self.env['textile.spinning.plan']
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
            plans |= purchase_orders.mapped('spinning_plan_id')
            moves = moves.mapped('move_orig_ids')
        return plans

    def _create_spinning_manufacturing_order(self):
        if not self.env['textile.spinning.plan']._is_create_mo_on_receipt_enabled():
            return
        req_enabled = self.env['textile.spinning.material.requisition']._is_material_requisition_enabled()
        allowed_states = ('waiting_material',) if req_enabled else ('draft', 'waiting_material')
        plans = self.env['textile.spinning.plan']
        dest_locations_by_plan = {}
        for picking in self:
            if picking.state != 'done' or picking.picking_type_code != 'incoming':
                continue
            purchase_orders = (
                picking.purchase_id
                | picking.move_ids.mapped('purchase_line_id.order_id')
            )
            for order in purchase_orders:
                plan = order.spinning_plan_id
                if (
                    plan
                    and plan.state in allowed_states
                    and not plan.production_id
                ):
                    plans |= plan
                    dest_locs = dest_locations_by_plan.setdefault(
                        plan.id, self.env['stock.location']
                    )
                    dest_locations_by_plan[plan.id] = dest_locs | picking.location_dest_id

        for plan in plans:
            extra_locs = dest_locations_by_plan.get(plan.id)
            if plan._get_fiber_shortages(extra_locations=extra_locs):
                continue
            production = plan._create_manufacturing_order()
            confirmed_pos = plan.purchase_ids.filtered(
                lambda po: po.state in ('purchase', 'done') and not po.spinning_production_id
            )
            if confirmed_pos:
                confirmed_pos.write({'spinning_production_id': production.id})
