"""Read-only manufacturing valuation diagnostic; run via odoo-bin shell."""
import json
from collections import Counter

modules = env['ir.module.module'].sudo().search([
    ('name', 'in', ['mrp', 'mrp_account', 'mrp_workorder', 'stock_account',
                    'mrp_subcontracting', 'mrp_subcontracting_account', 'mrp_repair',
                    'textile_payroll', 'textile_costing'])
])
log_model = env['mrp.workcenter.productivity']
productions = env['mrp.production'].sudo().search([('state', '=', 'done')])
products = productions.mapped('product_id')
methods = Counter(product.cost_method or 'unset' for product in products)
valuation_modes = Counter(product.valuation or 'unset' for product in products)
result = {
    'database': env.cr.dbname,
    'modules': {module.name: module.state for module in modules},
    'work_log_has_employee_cost': 'total_cost' in log_model._fields,
    'work_log_has_textile_operator': 'textile_operator_id' in log_model._fields,
    'completed_manufacturing_orders': len(productions),
    'finished_product_cost_methods': dict(methods),
    'finished_product_valuation_modes': dict(valuation_modes),
    'allocation_snapshots': env['textile.payroll.manufacturing.allocation'].sudo().search_count([]),
    'approved_or_paid_payroll_periods': env['textile.payroll.period'].sudo().search_count([
        ('state', 'in', ('approved', 'paid')),
    ]),
}
print('TEXTILE_VALUATION_DIAGNOSTIC=' + json.dumps(result, sort_keys=True))
