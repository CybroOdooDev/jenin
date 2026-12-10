from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_round


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    textile_additional_cost_ids = fields.One2many('textile.manufacturing.additional.cost', 'production_id',
        string='Additional Reporting Costs', groups='mrp.group_mrp_manager', copy=False)
    textile_additional_cost_total = fields.Monetary(compute='_compute_management_cost', currency_field='textile_cost_currency_id',
        string='Additional Reporting Cost Total', groups='mrp.group_mrp_manager')
    textile_management_total_cost = fields.Monetary(compute='_compute_management_cost', currency_field='textile_cost_currency_id',
        string='Reporting Cost Before By-product Allocation', groups='mrp.group_mrp_manager')
    textile_management_main_cost = fields.Monetary(compute='_compute_management_cost', currency_field='textile_cost_currency_id',
        string='Reporting Main Product Cost', groups='mrp.group_mrp_manager')

    @api.depends('textile_additional_cost_ids.amount', 'textile_total_cost', 'textile_main_cost',
                 'move_finished_ids.state', 'move_finished_ids.quantity', 'move_finished_ids.cost_share')
    def _compute_management_cost(self):
        for order in self:
            extra = sum(order.textile_additional_cost_ids.mapped('amount'))
            finished = order.move_finished_ids.filtered(
                lambda move: move.state == 'done' and not move.product_id.uom_id.is_zero(move._get_valued_qty()))
            main = finished.filtered(lambda move: move.product_id == order.product_id)
            share = float_round(1 - sum((finished - main).mapped('cost_share')) / 100, precision_rounding=0.0001)
            order.textile_additional_cost_total = extra
            order.textile_management_total_cost = order.textile_total_cost + extra
            order.textile_management_main_cost = order.textile_main_cost + extra * share if main else 0

    textile_rework_of_id = fields.Many2one(
        'mrp.production', string='Rework of Manufacturing Order', check_company=True,
        copy=False, ondelete='restrict', domain="[('company_id', '=', company_id)]",
        help='Original order whose output is being reworked by this order.',
    )
    textile_rework_order_ids = fields.One2many('mrp.production', 'textile_rework_of_id', string='Rework Orders')
    textile_rework_cost = fields.Monetary(compute='_compute_rework_cost', currency_field='textile_cost_currency_id',
        string='Linked Completed Rework Cost',
        help='Total cost of directly linked completed rework orders, excluding separate payroll allocations. May include the original product as a component; do not add it to original cost without removing that carried value.')
    textile_rework_carried_value = fields.Monetary(compute='_compute_rework_cost', currency_field='textile_cost_currency_id',
        string='Original Product Value Consumed by Rework',
        help='Value of completed rework component moves for the original product. This assumes those components came from the linked original order.')
    textile_rework_combined_cost = fields.Monetary(compute='_compute_rework_cost', currency_field='textile_cost_currency_id',
        string='Original and Rework Cost Less Carried Value',
        help='Original production cost plus directly linked completed rework costs, less their consumed original-product value. Excludes separate payroll and additional reporting costs.')
    textile_rework_reporting_available = fields.Boolean(compute='_compute_rework_reporting', groups='mrp.group_mrp_manager')
    textile_rework_reporting_total = fields.Monetary(
        compute='_compute_rework_reporting', currency_field='textile_cost_currency_id', groups='mrp.group_mrp_manager',
        string='Original and Rework Reporting Total',
        help='Includes additional reporting costs. Original-product components are deducted only when their stock moves are directly linked to the original completed output.')

    def _compute_rework_reporting(self):
        for order in self:
            reworks = order.textile_rework_order_ids.filtered(lambda item: item.state == 'done')
            original_moves = order.move_finished_ids.filtered(
                lambda move: move.state == 'done' and move.product_id == order.product_id)
            consumed = reworks.move_raw_ids.filtered(
                lambda move: move.state == 'done' and move.product_id == order.product_id)
            used_by_origin = {}
            verified = bool(reworks)
            for move in consumed:
                origins = move.move_orig_ids.filtered(lambda origin: origin.state == 'done')
                # A single direct source gives an unambiguous stock-move link.
                if len(origins) != 1 or origins not in original_moves:
                    verified = False
                    break
                origin = origins[0]
                used_by_origin[origin.id] = used_by_origin.get(origin.id, 0) + abs(move._get_valued_qty())
                if order.product_id.uom_id.compare(used_by_origin[origin.id], abs(origin._get_valued_qty())) > 0:
                    verified = False
                    break
            carried = sum(abs(move.value) for move in consumed) if verified else 0
            order.textile_rework_reporting_available = verified
            order.textile_rework_reporting_total = (
                order.textile_management_total_cost + sum(reworks.mapped('textile_management_total_cost')) - carried
                if verified else 0
            )

    @api.constrains('textile_rework_of_id', 'company_id')
    def _check_textile_rework_chain(self):
        for order in self:
            visited = set()
            current = order
            while current:
                if current in visited:
                    raise ValidationError(_('A manufacturing order cannot be linked to itself through a rework chain.'))
                visited.add(current)
                if current.company_id != order.company_id:
                    raise ValidationError(_('Rework orders must belong to the same company as the original order.'))
                current = current.textile_rework_of_id

    def _compute_rework_cost(self):
        for order in self:
            reworks = order.textile_rework_order_ids.filtered(lambda rework: rework.state == 'done')
            rework_cost = sum(reworks.mapped('textile_total_cost'))
            carried_moves = reworks.move_raw_ids.filtered(
                lambda move: move.state == 'done' and move.product_id == order.product_id)
            carried = abs(sum(carried_moves.mapped('value')))
            order.textile_rework_cost = rework_cost
            order.textile_rework_carried_value = carried
            order.textile_rework_combined_cost = order.textile_total_cost + rework_cost - carried if reworks else 0

    textile_cost_currency_id = fields.Many2one(related='company_id.currency_id')
    textile_cost_uom_id = fields.Many2one(related='product_id.uom_id', string='Unit Cost Basis')
    textile_order_uom_id = fields.Many2one(related='uom_id', string='Manufacturing Order Unit')
    textile_material_cost = fields.Monetary(compute='_compute_textile_cost', currency_field='textile_cost_currency_id')
    textile_operation_cost = fields.Monetary(compute='_compute_textile_cost', currency_field='textile_cost_currency_id')
    textile_extra_cost = fields.Monetary(compute='_compute_textile_cost', currency_field='textile_cost_currency_id')
    textile_total_cost = fields.Monetary(compute='_compute_textile_cost', currency_field='textile_cost_currency_id')
    textile_scrap_move_value = fields.Monetary(compute='_compute_textile_cost', currency_field='textile_cost_currency_id',
        string='Separate Scrap Move Value', help='Absolute value of completed scrap moves linked to this order. Shown separately from production cost to avoid double counting.')
    textile_byproduct_cost = fields.Monetary(compute='_compute_textile_cost', currency_field='textile_cost_currency_id', string='Allocated to By-products')
    textile_main_cost = fields.Monetary(compute='_compute_textile_cost', currency_field='textile_cost_currency_id', string='Allocated to Main Product')
    textile_unit_cost = fields.Monetary(compute='_compute_textile_cost', currency_field='textile_cost_currency_id', string='Cost per Product Unit')
    textile_valuation = fields.Monetary(compute='_compute_textile_cost', currency_field='textile_cost_currency_id', string='Main Product Stock Move Value')
    textile_valuation_difference = fields.Monetary(compute='_compute_textile_cost', currency_field='textile_cost_currency_id', string='Stock Value Less Allocated Cost')
    textile_estimated_cost = fields.Monetary(compute='_compute_textile_estimate', currency_field='textile_cost_currency_id', string='Estimated Main Product Cost')
    textile_bom_extra_unit_cost = fields.Monetary(
        compute='_compute_textile_bom_extra_cost', currency_field='textile_cost_currency_id',
        string='Current BoM Extra Cost per BoM Unit',
        help='The current extra cost on the bill of materials, per BoM unit. Existing manufacturing orders can retain an earlier extra unit cost.',
    )
    textile_planned_bom_extra_cost = fields.Monetary(
        compute='_compute_textile_bom_extra_cost', currency_field='textile_cost_currency_id',
        string='Planned BoM Extra Cost',
        help='Current BoM extra cost multiplied by the planned quantity in the BoM unit. It is already included in the current estimate.',
    )
    textile_estimated_unit_cost = fields.Monetary(compute='_compute_textile_estimate', currency_field='textile_cost_currency_id', string='Estimated Cost per Product Unit')
    textile_order_estimated_unit_cost = fields.Monetary(compute='_compute_textile_order_unit_cost', currency_field='textile_cost_currency_id', string='Estimated Cost per Order Unit')
    textile_order_unit_cost = fields.Monetary(compute='_compute_textile_order_unit_cost', currency_field='textile_cost_currency_id', string='Completed Cost per Order Unit')
    textile_unit_cost_variance = fields.Monetary(compute='_compute_textile_variance', currency_field='textile_cost_currency_id', string='Unit Cost Variance')
    textile_variance_available = fields.Boolean(compute='_compute_textile_variance')
    textile_baseline_recorded_at = fields.Datetime(string='Estimate Saved At', readonly=True, copy=False)
    textile_baseline_cost = fields.Monetary(string='Confirmed Estimate', currency_field='textile_cost_currency_id', readonly=True, copy=False)
    textile_baseline_unit_cost = fields.Monetary(string='Confirmed Estimate per Product Unit', currency_field='textile_cost_currency_id', readonly=True, copy=False)
    textile_baseline_uom_id = fields.Many2one('uom.uom', string='Confirmed Estimate Unit', readonly=True, copy=False)

    @api.depends('bom_id.extra_cost', 'bom_id.uom_id', 'bom_id.type', 'product_qty', 'uom_id')
    def _compute_textile_bom_extra_cost(self):
        for production in self:
            bom = production.bom_id
            applicable = bool(bom and bom.type == 'normal')
            quantity = (production.uom_id._compute_quantity(production.product_qty, bom.uom_id, round=False)
                        if applicable and production.uom_id and bom.uom_id else 0)
            production.textile_bom_extra_unit_cost = bom.extra_cost if applicable else 0
            production.textile_planned_bom_extra_cost = bom.extra_cost * quantity if applicable else 0

    def action_confirm(self):
        candidates = self.filtered(lambda order: order.state == 'draft' and order.bom_id
                                   and order.product_id and order.product_qty and not order.textile_baseline_recorded_at)
        values = {order.id: (order.textile_estimated_cost, order.textile_estimated_unit_cost, order.product_id.uom_id.id)
                  for order in candidates}
        result = super().action_confirm()
        for order in candidates.filtered(lambda order: order.state not in ('draft', 'cancel')):
            cost, unit_cost, uom_id = values[order.id]
            order.write({'textile_baseline_recorded_at': fields.Datetime.now(),
                         'textile_baseline_cost': cost, 'textile_baseline_unit_cost': unit_cost,
                         'textile_baseline_uom_id': uom_id})
        return result

    @api.depends('product_id.uom_id', 'uom_id', 'textile_estimated_unit_cost', 'textile_unit_cost')
    def _compute_textile_order_unit_cost(self):
        for production in self:
            product_uom = production.product_id.uom_id
            order_uom = production.uom_id
            production.textile_order_estimated_unit_cost = (
                product_uom._compute_price(production.textile_estimated_unit_cost, order_uom)
                if product_uom and order_uom else 0
            )
            production.textile_order_unit_cost = (
                product_uom._compute_price(production.textile_unit_cost, order_uom)
                if product_uom and order_uom else 0
            )

    @api.depends('textile_unit_cost', 'textile_estimated_unit_cost', 'bom_id', 'product_qty',
                 'product_id', 'move_finished_ids.state', 'move_finished_ids.quantity')
    def _compute_textile_variance(self):
        for production in self:
            main_moves = production.move_finished_ids.filtered(
                lambda move: move.state == 'done' and move.product_id == production.product_id
                and not move.product_id.uom_id.is_zero(move._get_valued_qty())
            )
            production.textile_variance_available = bool(main_moves and production.bom_id and production.product_qty)
            production.textile_unit_cost_variance = (
                production.textile_unit_cost - production.textile_estimated_unit_cost
                if production.textile_variance_available else 0
            )

    def _compute_textile_estimate(self):
        report = self.env['report.mrp.report_bom_structure']
        for production in self:
            production.textile_estimated_cost = 0
            production.textile_estimated_unit_cost = 0
            if not production.bom_id or not production.product_id or not production.product_qty:
                continue
            quantity = production.uom_id._compute_quantity(
                production.product_qty, production.bom_id.uom_id, round=False)
            data = report.with_company(production.company_id).with_context(minimized=False)._get_bom_data(
                production.bom_id, production.picking_type_id.warehouse_id,
                product=production.product_id, line_qty=quantity, ignore_stock=True)
            product_qty = production.uom_id._compute_quantity(
                production.product_qty, production.product_id.uom_id, round=False)
            production.textile_estimated_cost = data['bom_cost']
            production.textile_estimated_unit_cost = data['bom_cost'] / product_qty if product_qty else 0

    def _compute_textile_cost(self):
        for production in self:
            consumed = production.move_raw_ids.filtered(lambda move: move.state == 'done')
            finished = production.move_finished_ids.filtered(
                lambda move: move.state == 'done' and not move.product_id.uom_id.is_zero(move._get_valued_qty())
            )
            main = finished.filtered(lambda move: move.product_id == production.product_id)
            byproducts = finished - main
            quantity = sum(move._get_valued_qty() for move in main)
            production.textile_material_cost = abs(sum(consumed.mapped('value')))
            scrap = (production.all_move_raw_ids | production.all_move_ids).filtered(
                lambda move: move.is_scrap and move.state == 'done')
            production.textile_scrap_move_value = sum(abs(move.value) for move in scrap)
            production.textile_operation_cost = production.workorder_ids._cal_cost()
            production.textile_extra_cost = production.extra_cost * quantity
            production.textile_total_cost = (production.textile_material_cost + production.textile_operation_cost
                                             + production.textile_extra_cost)
            main_share = float_round(1 - sum(byproducts.mapped('cost_share')) / 100, precision_rounding=0.0001)
            production.textile_main_cost = production.textile_total_cost * main_share if quantity else 0.0
            production.textile_byproduct_cost = production.textile_total_cost - production.textile_main_cost if quantity else 0.0
            production.textile_unit_cost = production.textile_main_cost / quantity if quantity else 0.0
            production.textile_valuation = sum(main.mapped('value'))
            production.textile_valuation_difference = production.textile_valuation - production.textile_main_cost
