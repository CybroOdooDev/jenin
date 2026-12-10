from odoo import api, fields, models


class PayrollManufacturingAllocation(models.Model):
    _name = 'textile.payroll.manufacturing.allocation'
    _description = 'Payroll Manufacturing Allocation Snapshot'
    _order = 'id desc'
    _check_company_auto = True

    period_id = fields.Many2one('textile.payroll.period', required=True, ondelete='cascade', index=True, check_company=True)
    company_id = fields.Many2one(related='period_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    slip_id = fields.Many2one('textile.payslip', ondelete='set null', check_company=True)
    slip_reference = fields.Char(required=True)
    production_id = fields.Many2one('mrp.production', ondelete='restrict', check_company=True)
    roster_ids = fields.Many2many('textile.shift.roster', 'textile_pay_cost_roster_rel',
                                  'allocation_id', 'roster_id', string='Source Shifts', check_company=True)
    log_ids = fields.Many2many('mrp.workcenter.productivity', 'textile_pay_cost_log_rel',
                              'allocation_id', 'log_id', string='Source Work Logs', check_company=True)
    amount = fields.Monetary(required=True, currency_field='currency_id')
    odoo_employee_cost = fields.Monetary(string='Odoo Logged Employee Cost', currency_field='currency_id', readonly=True,
        help='Employee cost on source logs within the shift windows. Estimated work-order costs are excluded. This comparison does not alter valuation.')
    payroll_difference = fields.Monetary(string='Payroll Less Logged Employee Cost', currency_field='currency_id',
        compute='_compute_payroll_difference', help='Informational difference before by-product allocation; not a valuation adjustment.')
    run_key = fields.Char(required=True, index=True)
    generated_at = fields.Datetime(required=True)

    @api.depends('amount', 'odoo_employee_cost', 'production_id')
    def _compute_payroll_difference(self):
        for record in self:
            record.payroll_difference = record.amount - record.odoo_employee_cost if record.production_id else 0
