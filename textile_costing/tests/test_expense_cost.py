from odoo.addons.hr_expense.tests.common import TestExpenseCommon
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged


@tagged('post_install', '-at_install')
class TestExpenseManufacturingCost(TestExpenseCommon):
    def test_posted_expense_is_allocated_across_orders(self):
        expense = self.create_expenses({'name': 'Factory transport', 'total_amount_currency': 100})
        expense.action_submit()
        expense._do_approve()
        self.post_expenses(expense)
        self.assertIn(expense.state, ('posted', 'in_payment', 'paid'))
        product = self.env['product.product'].create({'name': 'Expense Allocation Product'})
        orders = self.env['mrp.production'].create([{'product_id': product.id}, {'product_id': product.id}])
        Costs = self.env['textile.manufacturing.additional.cost'].sudo()
        limit = expense.untaxed_amount
        first = Costs.create({'production_id': orders[0].id, 'description': 'Transport',
                              'source_expense_id': expense.id, 'amount': limit / 2})
        second = Costs.create({'production_id': orders[1].id, 'description': 'Transport',
                               'source_expense_id': expense.id, 'amount': limit / 2})
        self.assertEqual(expense.sudo().textile_manufacturing_cost_ids, first | second)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            second.amount = limit
        with self.assertRaises(UserError), self.cr.savepoint():
            expense.action_reset()

    def test_draft_expense_cannot_be_allocated(self):
        expense = self.create_expenses({'name': 'Draft factory expense'})
        product = self.env['product.product'].create({'name': 'Expense Draft Product'})
        order = self.env['mrp.production'].create({'product_id': product.id})
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env['textile.manufacturing.additional.cost'].sudo().create({
                'production_id': order.id, 'description': 'Draft expense',
                'source_expense_id': expense.id, 'amount': 1,
            })
