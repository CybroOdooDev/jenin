from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, TransactionCase, tagged
from odoo.addons.mrp_account.tests.common import TestBomPriceOperationCommon


@tagged('post_install', '-at_install')
class TestPayrollCostPreview(TransactionCase):
    def test_auto_refresh_moves_allocation_without_changing_approved_wages(self):
        employee = self.env['hr.employee'].create({'name': 'Refresh Operator', 'company_id': self.env.company.id})
        shift = self.env['textile.shift'].create({'name': 'Refresh Shift', 'timezone': 'UTC', 'hour_from': 8, 'hour_to': 16})
        period = self.env['textile.payroll.period'].create({
            'date_from': '2034-06-01', 'date_to': '2034-06-30', 'textile_auto_allocate': True,
        })
        self.env['textile.wage.profile'].create({
            'employee_id': employee.id, 'wage_type': 'time', 'pay_basis': 'daily',
            'base_rate': 100, 'date_from': '2034-06-01',
        })
        self.env['textile.shift.roster'].create({'date': '2034-06-04', 'employee_id': employee.id, 'shift_id': shift.id})
        product = self.env['product.product'].create({'name': 'Refresh Fabric'})
        center = self.env['mrp.workcenter'].create({'name': 'Refresh Center'})
        orders = self.env['mrp.production'].create([{'product_id': product.id}, {'product_id': product.id}])
        workorders = self.env['mrp.workorder'].create([
            {'name': 'Refresh Operation', 'workcenter_id': center.id, 'production_id': order.id}
            for order in orders
        ])
        log = self.env['mrp.workcenter.productivity'].create({
            'workorder_id': workorders[0].id, 'workcenter_id': center.id, 'user_id': self.env.user.id,
            'textile_operator_id': employee.id, 'company_id': self.env.company.id,
            'loss_id': self.env.ref('mrp.block_reason7').id,
            'date_start': '2034-06-04 08:00:00', 'date_end': '2034-06-04 16:00:00',
        })
        period.action_generate()
        period.action_approve()
        old_run = period.textile_active_run_key
        original_net = period.slip_ids.net
        log.workorder_id = workorders[1]
        period.invalidate_recordset(['textile_allocation_is_current'])
        self.assertFalse(period.textile_allocation_is_current)
        period._cron_refresh_manufacturing_allocations()
        self.assertNotEqual(period.textile_active_run_key, old_run)
        self.assertEqual(period.slip_ids.net, original_net)
        orders.invalidate_recordset(['textile_payroll_allocated'])
        self.assertEqual(orders[0].textile_payroll_allocated, 0)
        self.assertEqual(orders[1].textile_payroll_allocated, 100)
        refreshed_run = period.textile_active_run_key
        log.date_end = '2034-06-04 15:00:00'
        period.invalidate_recordset(['textile_allocation_is_current'])
        self.assertFalse(period.textile_allocation_is_current)
        period._cron_refresh_manufacturing_allocations()
        self.assertEqual(period.textile_active_run_key, refreshed_run)
        self.assertEqual(period.slip_ids.net, original_net)

    def test_draft_period_cannot_be_allocated(self):
        period = self.env['textile.payroll.period'].create({
            'date_from': '2025-01-01', 'date_to': '2025-01-31',
        })
        with self.assertRaises(UserError):
            period.action_preview_manufacturing_payroll_cost()

    def test_approved_payroll_without_work_logs_stays_unallocated(self):
        employee = self.env['hr.employee'].create({'name': 'No Work Log Operator', 'company_id': self.env.company.id})
        shift = self.env['textile.shift'].create({
            'name': 'No Work Log Shift', 'timezone': 'UTC', 'hour_from': 8, 'hour_to': 16,
        })
        period = self.env['textile.payroll.period'].create({
            'date_from': '2032-06-01', 'date_to': '2032-06-30', 'textile_auto_allocate': True,
        })
        self.env['textile.wage.profile'].create({
            'employee_id': employee.id, 'wage_type': 'hybrid', 'pay_basis': 'daily',
            'base_rate': 100, 'default_piece_rate': 2, 'date_from': '2032-06-01',
        })
        roster = self.env['textile.shift.roster'].create({
            'date': '2032-06-04', 'employee_id': employee.id, 'shift_id': shift.id,
            'output_uom_id': self.env.ref('uom.product_uom_unit').id, 'output_qty': 20,
        })
        self.env['hr.attendance'].create({
            'employee_id': employee.id, 'textile_roster_id': roster.id,
            'check_in': '2032-06-04 08:00:00', 'check_out': '2032-06-04 16:00:00',
        })
        period.action_generate()
        self.env['textile.payslip.line'].create({
            'slip_id': period.slip_ids.id, 'name': 'Production bonus', 'category': 'earning',
            'amount': 30, 'textile_allocate_to_manufacturing': True,
        })
        self.env['textile.payslip.line'].create({
            'slip_id': period.slip_ids.id, 'name': 'Other earning', 'category': 'earning', 'amount': 40,
        })
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env['textile.payslip.line'].create({
                'slip_id': period.slip_ids.id, 'name': 'Deduction', 'category': 'deduction',
                'amount': 10, 'textile_allocate_to_manufacturing': True,
            })
        period.action_approve()
        self.assertTrue(period.textile_active_run_key)
        self.assertEqual(len(period.textile_allocation_ids), 1)
        snapshot = period.textile_allocation_ids
        self.assertFalse(snapshot.production_id)
        self.assertEqual(snapshot.amount, 170)
        self.assertEqual(snapshot.payroll_difference, 0)

    def test_monthly_rest_pay_stays_unallocated(self):
        employee = self.env['hr.employee'].create({'name': 'Monthly Allocation Operator', 'company_id': self.env.company.id})
        shift = self.env['textile.shift'].create({'name': 'Monthly Allocation Shift', 'timezone': 'UTC', 'hour_from': 8, 'hour_to': 16})
        period = self.env['textile.payroll.period'].create({
            'date_from': '2036-07-01', 'date_to': '2036-07-31', 'pay_monthly_rest_days': True,
        })
        self.env['textile.wage.profile'].create({
            'employee_id': employee.id, 'wage_type': 'time', 'pay_basis': 'monthly',
            'base_rate': 3100, 'date_from': '2036-07-01',
        })
        self.env['textile.shift.roster'].create({'date': '2036-07-04', 'employee_id': employee.id, 'shift_id': shift.id})
        product = self.env['product.product'].create({'name': 'Monthly Allocation Fabric'})
        center = self.env['mrp.workcenter'].create({'name': 'Monthly Allocation Center'})
        production = self.env['mrp.production'].create({'product_id': product.id})
        workorder = self.env['mrp.workorder'].create({
            'name': 'Monthly Allocation Work', 'workcenter_id': center.id, 'production_id': production.id,
        })
        log = self.env['mrp.workcenter.productivity'].create({
            'workorder_id': workorder.id, 'workcenter_id': center.id, 'user_id': self.env.user.id,
            'textile_operator_id': employee.id, 'company_id': self.env.company.id,
            'loss_id': self.env.ref('mrp.block_reason7').id,
            'date_start': '2036-07-04 08:00:00', 'date_end': '2036-07-04 16:00:00',
        })
        period.action_generate()
        period.action_approve()
        period.action_preview_manufacturing_payroll_cost()
        self.assertEqual(production.textile_payroll_allocated, 100)
        unallocated = period.textile_allocation_ids.filtered(lambda row: not row.production_id)
        self.assertEqual(sum(unallocated.mapped('amount')), 3000)
        log.date_end = '2036-07-04 15:00:00'
        period.invalidate_recordset(['textile_allocation_is_current'])
        production.invalidate_recordset(['textile_payroll_stale', 'textile_payroll_allocated'])
        self.assertFalse(period.textile_allocation_is_current)
        self.assertTrue(production.textile_payroll_stale)
        self.assertEqual(production.textile_payroll_allocated, 0)
        with self.assertRaisesRegex(UserError, 'Payroll inputs changed'):
            period.action_preview_manufacturing_payroll_cost()

    def test_approved_leave_pay_remains_unallocated(self):
        employee = self.env['hr.employee'].create({
            'name': 'Leave Allocation Operator', 'company_id': self.env.company.id,
            'resource_calendar_id': self.env.company.resource_calendar_id.id,
        })
        shift = self.env['textile.shift'].create({'name': 'Leave Allocation Shift', 'timezone': 'UTC', 'hour_from': 8, 'hour_to': 16})
        period = self.env['textile.payroll.period'].create({
            'date_from': '2031-05-01', 'date_to': '2031-05-31', 'include_approved_leave': True,
        })
        self.env['textile.wage.profile'].create({
            'employee_id': employee.id, 'wage_type': 'time', 'pay_basis': 'daily',
            'base_rate': 100, 'date_from': '2031-05-01',
        })
        self.env['textile.shift.roster'].create({'date': '2031-05-05', 'employee_id': employee.id, 'shift_id': shift.id})
        time_type = self.env['hr.work.entry.type'].create({
            'name': 'Paid Allocation Leave', 'code': 'PALLOC', 'count_as': 'absence',
            'requires_allocation': False, 'request_unit': 'day', 'unit_of_measure': 'day', 'amount_rate': 1,
        })
        leave = self.env['hr.leave'].create({
            'name': 'Allocation Leave', 'employee_id': employee.id, 'work_entry_type_id': time_type.id,
            'request_date_from': '2031-05-06', 'request_date_to': '2031-05-06',
        })
        leave.action_approve()
        self.assertEqual(leave.state, 'validate')
        product = self.env['product.product'].create({'name': 'Leave Allocation Fabric'})
        center = self.env['mrp.workcenter'].create({'name': 'Leave Allocation Center'})
        production = self.env['mrp.production'].create({'product_id': product.id})
        workorder = self.env['mrp.workorder'].create({
            'name': 'Leave Allocation Work', 'workcenter_id': center.id, 'production_id': production.id,
        })
        self.env['mrp.workcenter.productivity'].create({
            'workorder_id': workorder.id, 'workcenter_id': center.id, 'user_id': self.env.user.id,
            'textile_operator_id': employee.id, 'company_id': self.env.company.id,
            'loss_id': self.env.ref('mrp.block_reason7').id,
            'date_start': '2031-05-05 08:00:00', 'date_end': '2031-05-05 16:00:00',
        })
        period.action_generate()
        period.action_approve()
        leave_amount = sum(period.slip_ids.line_ids.filtered(lambda line: line.code == 'LEAVE').mapped('amount'))
        self.assertGreater(leave_amount, 0)
        period.action_preview_manufacturing_payroll_cost()
        self.assertEqual(production.textile_payroll_allocated, 100)
        unallocated = period.textile_allocation_ids.filtered(lambda row: not row.production_id)
        self.assertEqual(sum(unallocated.mapped('amount')), leave_amount)

    def test_approved_payroll_is_split_by_logged_order_time(self):
        employee = self.env['hr.employee'].create({'name': 'Allocation Operator', 'company_id': self.env.company.id})
        shift = self.env['textile.shift'].create({
            'name': 'Allocation Shift', 'timezone': 'UTC', 'hour_from': 8, 'hour_to': 16,
        })
        period = self.env['textile.payroll.period'].create({
            'date_from': '2031-05-01', 'date_to': '2031-05-31', 'include_approved_leave': True,
        })
        self.env['textile.wage.profile'].create({
            'employee_id': employee.id, 'wage_type': 'hybrid', 'pay_basis': 'daily',
            'base_rate': 100, 'default_piece_rate': 2, 'date_from': '2031-05-01',
        })
        self.env['textile.shift.roster'].create({
            'date': '2031-05-04', 'employee_id': employee.id, 'shift_id': shift.id,
            'output_uom_id': self.env.ref('uom.product_uom_unit').id, 'output_qty': 20,
        })
        product = self.env['product.product'].create({'name': 'Allocation Fabric'})
        center = self.env['mrp.workcenter'].create({'name': 'Allocation Center'})
        productions = self.env['mrp.production']
        for start, end in (('2031-05-04 08:00:00', '2031-05-04 10:00:00'),
                           ('2031-05-04 10:00:00', '2031-05-04 16:00:00')):
            production = self.env['mrp.production'].create({'product_id': product.id})
            productions |= production
            workorder = self.env['mrp.workorder'].create({
                'name': 'Allocation Operation', 'workcenter_id': center.id, 'production_id': production.id,
            })
            self.env['mrp.workcenter.productivity'].create({
                'workorder_id': workorder.id, 'workcenter_id': center.id, 'user_id': self.env.user.id,
                'textile_operator_id': employee.id, 'company_id': self.env.company.id,
                'loss_id': self.env.ref('mrp.block_reason7').id, 'date_start': start, 'date_end': end,
            })
        period.action_generate()
        period.action_approve()
        period.action_preview_manufacturing_payroll_cost()
        self.assertIn('%s: %s' % (productions[0].display_name, period.currency_id.format(35)), period.textile_cost_preview)
        self.assertIn('%s: %s' % (productions[1].display_name, period.currency_id.format(105)), period.textile_cost_preview)
        self.assertIn(period.currency_id.format(0), period.textile_cost_preview)
        snapshots = period.textile_allocation_ids
        self.assertEqual(len(snapshots), 2)
        self.assertEqual(set(snapshots.mapped('production_id').ids), set(productions.ids))
        self.assertEqual(sum(snapshots.mapped('amount')), 140)
        self.assertTrue(all(record.slip_id and record.roster_ids and record.log_ids for record in snapshots))
        for record in snapshots:
            self.assertAlmostEqual(record.payroll_difference, record.amount - record.odoo_employee_cost, places=2)
        period.action_preview_manufacturing_payroll_cost()
        self.assertEqual(len(period.textile_allocation_ids), 4)
        self.assertEqual(len(set(period.textile_allocation_ids.mapped('run_key'))), 2)
        productions.invalidate_recordset(['textile_payroll_allocated'])
        self.assertAlmostEqual(productions[0].textile_payroll_allocated, 35, places=2)
        self.assertAlmostEqual(productions[1].textile_payroll_allocated, 105, places=2)
        period.action_reset()
        productions.invalidate_recordset(['textile_payroll_allocated'])
        self.assertEqual(productions[0].textile_payroll_allocated, 0)
        self.env['textile.payslip.line'].create({
            'slip_id': period.slip_ids.id, 'name': 'Production bonus', 'category': 'earning',
            'amount': 30, 'textile_allocate_to_manufacturing': True,
        })
        period.action_approve()
        period.action_preview_manufacturing_payroll_cost()
        productions.invalidate_recordset(['textile_payroll_allocated'])
        self.assertAlmostEqual(productions[0].textile_payroll_allocated, 42.5, places=2)
        self.assertAlmostEqual(productions[1].textile_payroll_allocated, 127.5, places=2)


class TestStandardCostPayrollComparison(TestBomPriceOperationCommon):
    _test_user_groups = (
        'mrp.group_mrp_user', 'mrp.group_mrp_routings', 'stock.group_stock_manager',
        'account.group_account_invoice', 'hr.group_hr_manager',
    )
    _test_user_name = 'Payroll Cost Test User'

    def test_partial_production_allocates_shift_once_across_backorder(self):
        self.dining_table.sudo().categ_id = self.category_standard
        self._make_in_move(self.glass, 2, 10)
        original = self._create_mo(self.bom_1, 2)
        self._produce(original, 1)
        action = original.button_mark_done()
        backorder_form = Form(self.env['mrp.production.backorder'].with_context(**action['context']))
        backorder_form.save().action_backorder()
        backorder = (original.production_group_id.production_ids - original).sorted('id')[-1:]
        self._produce(backorder)
        backorder.button_mark_done()

        employee = self.env['hr.employee'].sudo().create({'name': 'Backorder Operator', 'company_id': self.company.id})
        shift = self.env['textile.shift'].sudo().create({
            'name': 'Backorder Shift', 'timezone': 'UTC', 'hour_from': 8, 'hour_to': 16,
            'company_id': self.company.id,
        })
        period = self.env['textile.payroll.period'].sudo().create({
            'date_from': '2034-07-01', 'date_to': '2034-07-31', 'company_id': self.company.id,
        })
        self.env['textile.wage.profile'].sudo().create({
            'employee_id': employee.id, 'company_id': self.company.id, 'wage_type': 'time',
            'pay_basis': 'daily', 'base_rate': 100, 'date_from': '2034-07-01',
        })
        self.env['textile.shift.roster'].sudo().create({
            'date': '2034-07-04', 'employee_id': employee.id, 'shift_id': shift.id,
            'company_id': self.company.id,
        })
        for order, start, end in (
            (original, '2034-07-04 08:00:00', '2034-07-04 10:00:00'),
            (backorder, '2034-07-04 10:00:00', '2034-07-04 16:00:00'),
        ):
            wo = order.workorder_ids[:1]
            self.env['mrp.workcenter.productivity'].sudo().create({
                'workorder_id': wo.id, 'workcenter_id': wo.workcenter_id.id, 'user_id': self.env.user.id,
                'textile_operator_id': employee.id, 'company_id': self.company.id,
                'loss_id': self.env.ref('mrp.block_reason7').id, 'date_start': start, 'date_end': end,
            })
        period.action_generate()
        period.action_approve()
        period.action_preview_manufacturing_payroll_cost()
        (original | backorder).invalidate_recordset()
        self.assertAlmostEqual(original.textile_payroll_allocated, 25, places=2)
        self.assertAlmostEqual(backorder.textile_payroll_allocated, 75, places=2)
        self.assertAlmostEqual(sum(period.textile_allocation_ids.mapped('amount')), 100, places=2)
        stock_values = (original.textile_valuation, backorder.textile_valuation)
        period.action_preview_manufacturing_payroll_cost()
        (original | backorder).invalidate_recordset()
        self.assertAlmostEqual(original.textile_payroll_allocated, 25, places=2)
        self.assertAlmostEqual(backorder.textile_payroll_allocated, 75, places=2)
        self.assertEqual((original.textile_valuation, backorder.textile_valuation), stock_values)

    def test_completed_standard_cost_keeps_stock_value_and_shares_payroll(self):
        self.dining_table.sudo().categ_id = self.category_standard
        self._make_in_move(self.glass, 1, 10)
        mo = self._create_mo(self.bom_1, 1)
        self._produce(mo)
        mo.button_mark_done()
        employee = self.env['hr.employee'].sudo().create({'name': 'Standard Cost Operator', 'company_id': self.company.id})
        shift = self.env['textile.shift'].sudo().create({
            'name': 'Standard Cost Shift', 'timezone': 'UTC', 'hour_from': 8, 'hour_to': 16,
            'company_id': self.company.id,
        })
        period = self.env['textile.payroll.period'].sudo().create({
            'date_from': '2033-07-01', 'date_to': '2033-07-31', 'company_id': self.company.id,
        })
        self.env['textile.wage.profile'].sudo().create({
            'employee_id': employee.id, 'company_id': self.company.id, 'wage_type': 'time',
            'pay_basis': 'daily', 'base_rate': 100, 'date_from': '2033-07-01',
        })
        self.env['textile.shift.roster'].sudo().create({
            'date': '2033-07-04', 'employee_id': employee.id, 'shift_id': shift.id,
            'company_id': self.company.id,
        })
        workorder = mo.workorder_ids[:1]
        self.env['mrp.workcenter.productivity'].sudo().create({
            'workorder_id': workorder.id, 'workcenter_id': workorder.workcenter_id.id,
            'user_id': self.env.user.id, 'textile_operator_id': employee.id, 'company_id': self.company.id,
            'loss_id': self.env.ref('mrp.block_reason7').id,
            'date_start': '2033-07-04 08:00:00', 'date_end': '2033-07-04 16:00:00',
        })
        period.action_generate()
        period.action_approve()
        mo.invalidate_recordset()
        original_stock_value = mo.textile_valuation
        original_main_cost = mo.textile_main_cost
        period.action_preview_manufacturing_payroll_cost()
        mo.invalidate_recordset()
        self.assertTrue(mo.textile_payroll_comparison_available)
        self.assertAlmostEqual(mo.textile_payroll_allocated, 100, places=2)
        self.assertAlmostEqual(mo.textile_payroll_adjusted_cost, original_main_cost + 87, places=2)
        self.assertAlmostEqual(mo.textile_valuation, original_stock_value, places=2)
        self.assertAlmostEqual(mo.textile_payroll_cost_variance,
                               mo.textile_payroll_adjusted_cost - original_stock_value, places=2)
        self.env['textile.manufacturing.additional.cost'].sudo().create({
            'production_id': mo.id, 'category': 'overhead', 'description': 'Factory overhead', 'amount': 100,
        })
        mo.invalidate_recordset()
        self.assertAlmostEqual(mo.textile_payroll_adjusted_cost, original_main_cost + 174, places=2)
        self.assertAlmostEqual(mo.textile_valuation, original_stock_value, places=2)
        parent = self._create_mo(self.bom_1, 1, confirm=False)
        mo.textile_rework_of_id = parent
        parent.invalidate_recordset()
        self.assertAlmostEqual(parent.textile_rework_payroll_allocated, 100, places=2)
        self.assertAlmostEqual(parent.textile_rework_payroll_overlap, mo.textile_payroll_overlap, places=2)
