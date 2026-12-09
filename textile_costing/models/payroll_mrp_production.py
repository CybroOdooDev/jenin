from odoo import fields, models
from odoo.tools import float_round


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    textile_payroll_allocated = fields.Monetary(compute='_compute_payroll_comparison', currency_field='textile_cost_currency_id', groups='hr.group_hr_manager', string='Approved Payroll Allocation')
    textile_payroll_overlap = fields.Monetary(compute='_compute_payroll_comparison', currency_field='textile_cost_currency_id', groups='hr.group_hr_manager', string='Overlapping Logged Employee Cost')
    textile_payroll_adjusted_cost = fields.Monetary(compute='_compute_payroll_comparison', currency_field='textile_cost_currency_id', groups='hr.group_hr_manager', string='Payroll-adjusted Main Product Cost')
    textile_payroll_cost_variance = fields.Monetary(compute='_compute_payroll_comparison', currency_field='textile_cost_currency_id', groups='hr.group_hr_manager', string='Payroll-adjusted Cost Less Stock Value')
    textile_payroll_comparison_available = fields.Boolean(compute='_compute_payroll_comparison', groups='hr.group_hr_manager')
    textile_payroll_stale = fields.Boolean(compute='_compute_payroll_comparison', groups='hr.group_hr_manager', string='Payroll Allocation Needs Review')
    textile_rework_payroll_allocated = fields.Monetary(compute='_compute_rework_payroll', currency_field='textile_cost_currency_id', groups='hr.group_hr_manager', string='Linked Rework Payroll Allocation')
    textile_rework_payroll_overlap = fields.Monetary(compute='_compute_rework_payroll', currency_field='textile_cost_currency_id', groups='hr.group_hr_manager', string='Linked Rework Logged Employee Cost')
    textile_rework_payroll_total = fields.Monetary(compute='_compute_rework_payroll', currency_field='textile_cost_currency_id', groups='hr.group_hr_manager', string='Original and Rework Cost with Payroll')
    textile_rework_payroll_available = fields.Boolean(compute='_compute_rework_payroll', groups='hr.group_hr_manager')

    def _compute_rework_payroll(self):
        for production in self:
            reworks = production.textile_rework_order_ids.filtered(lambda order: order.state == 'done')
            production.textile_rework_payroll_allocated = sum(reworks.mapped('textile_payroll_allocated'))
            production.textile_rework_payroll_overlap = sum(reworks.mapped('textile_payroll_overlap'))
            orders = production | reworks
            available = bool(reworks and self.env.user.has_group('mrp.group_mrp_manager') and
                             production.textile_rework_reporting_available and
                             all(order.textile_payroll_comparison_available for order in orders))
            production.textile_rework_payroll_available = available
            production.textile_rework_payroll_total = (
                production.textile_rework_reporting_total + sum(orders.mapped('textile_payroll_allocated'))
                - sum(orders.mapped('textile_payroll_overlap')) if available else 0)

    def _compute_payroll_comparison(self):
        Allocation = self.env['textile.payroll.manufacturing.allocation']
        for production in self:
            records = Allocation.search([
                ('production_id', '=', production._origin.id), ('company_id', '=', production.company_id.id),
                ('period_id.state', 'in', ['approved', 'paid']),
            ]) if production._origin.id else Allocation.browse()
            records = records.filtered(lambda row: row.period_id.textile_active_run_key and
                                       row.run_key == row.period_id.textile_active_run_key)
            stale = any(not row.period_id.textile_allocation_is_current for row in records)
            records = records.filtered(lambda row: row.period_id.textile_allocation_is_current)
            payroll = sum(records.mapped('amount'))
            overlap = sum(records.mapped('odoo_employee_cost'))
            finished = production.move_finished_ids.filtered(
                lambda move: move.state == 'done' and not move.product_id.uom_id.is_zero(move._get_valued_qty()))
            main = finished.filtered(lambda move: move.product_id == production.product_id)
            byproducts = finished - main
            share = float_round(1 - sum(byproducts.mapped('cost_share')) / 100, precision_rounding=0.0001)
            available = bool(records and main and not stale)
            # A subcontract order needs the current supplier comparison to
            # produce a complete combined figure. Do not silently fall back
            # to the older recorded charge when that comparison is missing.
            if (available and 'textile_subcontract_source_available' in production._fields
                    and production.bom_id.type == 'subcontract'):
                available = bool(self.env.user.has_group('mrp.group_mrp_manager') and
                                 production.textile_subcontract_source_available)
            base_main_cost = production.sudo().textile_management_main_cost if available else 0
            if (available and 'textile_subcontract_source_available' in production._fields and
                    production.textile_subcontract_source_available and
                    self.env.user.has_group('mrp.group_mrp_manager')):
                base_main_cost = production.textile_subcontract_updated_main
            adjusted = base_main_cost + (payroll - overlap) * share if available else 0
            production.textile_payroll_allocated = payroll
            production.textile_payroll_overlap = overlap
            production.textile_payroll_comparison_available = available
            production.textile_payroll_stale = stale
            production.textile_payroll_adjusted_cost = adjusted
            production.textile_payroll_cost_variance = adjusted - production.textile_valuation if available else 0
