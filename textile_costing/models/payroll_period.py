from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
import json
from uuid import uuid4

from odoo import Command, api, fields, models, _
from odoo.exceptions import UserError
from odoo.addons.textile_costing.models.payroll_allocation import allocate_approved_pay, round_allocations, split_piece_pay
from odoo.addons.textile_costing.models.wage_allocation import allocate_shift_wage
from odoo.addons.textile_payroll.models import wage_engine
from odoo.tools.date_utils import sum_intervals
from odoo.tools.intervals import Intervals


class PayrollPeriod(models.Model):
    _inherit = 'textile.payroll.period'

    textile_cost_preview = fields.Text(string='Manufacturing Payroll Allocation Preview', readonly=True, copy=False,
                                      groups='hr.group_hr_manager')
    textile_allocation_ids = fields.One2many('textile.payroll.manufacturing.allocation', 'period_id',
                                           string='Allocation Snapshots', groups='hr.group_hr_manager')
    textile_active_run_key = fields.Char(readonly=True, copy=False, groups='hr.group_hr_manager')
    textile_allocation_log_signature = fields.Char(readonly=True, copy=False, groups='hr.group_hr_manager')
    textile_auto_allocate = fields.Boolean(string='Allocate Manufacturing Costs on Approval', default=False,
        groups='hr.group_hr_manager', copy=False,
        help='Generate an allocation at approval and refresh it after work-log changes when approved payroll inputs still match. Changes to wage inputs require payroll reapproval.')
    textile_allocation_is_current = fields.Boolean(compute='_compute_textile_allocation_is_current',
        groups='hr.group_hr_manager', string='Manufacturing Allocation Is Current')

    def _manufacturing_log_signature(self):
        self.ensure_one()
        rosters = self.slip_ids.roster_ids.filtered(lambda roster: roster.start_at and roster.end_at)
        logs = self.env['mrp.workcenter.productivity']
        if rosters:
            logs = logs.search([
                ('company_id', '=', self.company_id.id), ('workorder_id', '!=', False),
                ('loss_type', 'in', ['productive', 'performance']),
                ('date_start', '<', max(rosters.mapped('end_at'))),
                ('date_end', '>', min(rosters.mapped('start_at'))),
            ], order='id')
        payload = [(log.id, log.write_date, log.workorder_id.id, log.workorder_id.production_id.id,
                    log.workorder_id.write_date, log.textile_operator_id.id, log.user_id.id,
                    log.date_start, log.date_end, log.loss_type,
                    log.total_cost if 'total_cost' in log._fields else None) for log in logs]
        return sha256(json.dumps(payload, default=str).encode()).hexdigest()

    @api.depends('state', 'textile_active_run_key', 'input_signature', 'textile_allocation_log_signature')
    def _compute_textile_allocation_is_current(self):
        for period in self:
            current = bool(period.state in ('approved', 'paid') and period.textile_active_run_key and period.input_signature)
            if current:
                _employees, inputs = period._payroll_inputs()
                current = (period.input_signature == period._sign_inputs(inputs) and
                           period.textile_allocation_log_signature == period._manufacturing_log_signature())
            period.textile_allocation_is_current = current

    @api.model
    def _cron_refresh_manufacturing_allocations(self):
        periods = self.search([('state', 'in', ['approved', 'paid']), ('textile_auto_allocate', '=', True),
                               ('textile_active_run_key', '!=', False)])
        for period in periods:
            with self.env.cr.savepoint():
                _employees, inputs = period._payroll_inputs()
                if (period.input_signature == period._sign_inputs(inputs) and
                        period.textile_allocation_log_signature != period._manufacturing_log_signature()):
                    period.action_preview_manufacturing_payroll_cost()

    def action_approve(self):
        result = super().action_approve()
        for period in self.filtered('textile_auto_allocate'):
            period.action_preview_manufacturing_payroll_cost()
        return result

    def action_reset(self):
        result = super().action_reset()
        self.write({'textile_active_run_key': False, 'textile_allocation_log_signature': False})
        return result

    def action_preview_manufacturing_payroll_cost(self):
        self.ensure_one()
        self._require_manager()
        if self.state not in ('approved', 'paid'):
            raise UserError(_('Approve the payroll period before previewing manufacturing allocations.'))
        self.check_access('read')
        _employees, payroll_inputs = self._payroll_inputs()
        if self.input_signature != self._sign_inputs(payroll_inputs):
            raise UserError(_('Payroll inputs changed after approval. Reset and recompute the period before allocation.'))
        input_by_employee = {employee.id: (entries, leave_entries)
                             for employee, _rosters, entries, _profiles, _rest_rates, leave_entries in payroll_inputs}
        totals = defaultdict(Decimal)
        unallocated = Decimal(0)
        source_details = []
        snapshot_values = []
        run_key = str(uuid4())
        generated_at = fields.Datetime.now()
        logs_model = self.env['mrp.workcenter.productivity']
        for slip in self.slip_ids:
            employee = slip.employee_id
            shifts = {}
            order_logs = defaultdict(set)
            order_rosters = defaultdict(set)
            order_employee_cost = defaultdict(Decimal)
            for roster in slip.roster_ids:
                if not roster.start_at or not roster.end_at:
                    continue
                logs = logs_model.search([
                    ('company_id', '=', self.company_id.id), ('workorder_id', '!=', False),
                    ('loss_type', 'in', ['productive', 'performance']),
                    ('date_start', '<', roster.end_at), ('date_end', '>', roster.start_at),
                ])
                def employee_for(log):
                    return (log.textile_operator_id or
                            (log.employee_id if 'employee_id' in log._fields else False) or
                            log.user_id.employee_id)
                logs = logs.filtered(lambda log: employee_for(log) == employee and log.date_end > log.date_start)
                intervals = [(log.workorder_id.production_id.id, log.date_start, log.date_end) for log in logs]
                for log in logs:
                    order_id = log.workorder_id.production_id.id
                    order_logs[order_id].add(log.id)
                    order_rosters[order_id].add(roster.id)
                    if 'total_cost' in log._fields and not log.workorder_id._should_estimate_cost():
                        duration = (log.date_end - log.date_start).total_seconds()
                        overlap = (min(log.date_end, roster.end_at) - max(log.date_start, roster.start_at)).total_seconds()
                        if duration > 0 and overlap > 0:
                            order_employee_cost[order_id] += (Decimal(str(log.total_cost)) * Decimal(str(overlap))
                                                               / Decimal(str(duration)))
                order_weights = allocate_shift_wage(1, roster.start_at, roster.end_at, intervals)
                windows = [(max(log.date_start, roster.start_at), min(log.date_end, roster.end_at), log) for log in logs]
                hours = sum_intervals(Intervals(windows)) if windows else 0
                shifts[roster.id] = (hours, order_weights)
                source_details.append(_(
                    'Payslip %(slip)s; employee %(employee)s; shift %(shift)s; logged hours %(hours).2f; work logs %(logs)s',
                    slip=slip.id, employee=employee.display_name, shift=roster.display_name,
                    hours=hours, logs=', '.join(str(log.id) for log in logs) or '-'))
            approved_base = sum((Decimal(str(line.amount)) for line in slip.line_ids if line.code == 'BASIC'), Decimal(0))
            entries, leave_entries = input_by_employee.get(employee.id, ([], []))
            days = (self.date_to - self.date_from).days + 1
            worked_base = wage_engine.period_amounts(
                entries, days, self.currency_id.rounding, leave_entries=leave_entries,
                pay_monthly_rest_days=False,
            )['basic']
            selected_manual = sum((Decimal(str(line.amount)) for line in slip.line_ids
                                   if line.code == 'MANUAL' and line.category == 'earning'
                                   and line.textile_allocate_to_manufacturing), Decimal(0))
            base = min(approved_base, max(Decimal(0), worked_base)) + selected_manual
            pieces = defaultdict(Decimal)
            excluded = approved_base - (base - selected_manual) + sum(
                (Decimal(str(line.amount)) for line in slip.line_ids if line.code == 'LEAVE'), Decimal(0))
            slip_unallocated = excluded
            for line in slip.line_ids.filtered(lambda item: item.code == 'PIECE'):
                source = {roster.id: roster.piece_wages for roster in line.roster_ids}
                split, missing = split_piece_pay(line.amount, source)
                slip_unallocated += missing
                for roster_id, amount in split.items():
                    pieces[roster_id] += amount
            allocated, missing = allocate_approved_pay(base, pieces, shifts)
            slip_unallocated += missing
            allocated, slip_unallocated = round_allocations(allocated, slip_unallocated, self.currency_id.rounding)
            unallocated += slip_unallocated
            for order_id, amount in allocated.items():
                totals[order_id] += amount
                snapshot_values.append({
                    'period_id': self.id, 'slip_id': slip.id, 'slip_reference': str(slip.id),
                    'production_id': order_id, 'amount': float(amount), 'run_key': run_key,
                    'odoo_employee_cost': float(order_employee_cost[order_id]),
                    'generated_at': generated_at, 'roster_ids': [Command.set(list(order_rosters[order_id]))],
                    'log_ids': [Command.set(list(order_logs[order_id]))],
                })
            if slip_unallocated:
                snapshot_values.append({
                    'period_id': self.id, 'slip_id': slip.id, 'slip_reference': str(slip.id),
                    'amount': float(slip_unallocated), 'run_key': run_key, 'generated_at': generated_at,
                    'roster_ids': [Command.set(slip.roster_ids.ids)],
                })
        if snapshot_values:
            self.env['textile.payroll.manufacturing.allocation'].sudo().create(snapshot_values)
        lines = [_('Preview only: amounts are not posted to inventory valuation.')]
        for order in self.env['mrp.production'].browse(sorted(totals)).exists():
            lines.append('%s: %s' % (order.display_name, self.currency_id.format(float(totals[order.id]))))
        lines.append(_('Unallocated eligible payroll, rest and leave pay: %s', self.currency_id.format(float(unallocated))))
        lines.append(_('Source records (preview at %s):', fields.Datetime.now()))
        lines.extend(source_details)
        self.write({'textile_cost_preview': '\n'.join(lines), 'textile_active_run_key': run_key,
                    'textile_allocation_log_signature': self._manufacturing_log_signature()})
        return True
