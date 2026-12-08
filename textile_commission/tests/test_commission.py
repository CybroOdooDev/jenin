# -*- coding: utf-8 -*-
import datetime

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.sale.tests.common import TestSaleCommon


@tagged('post_install', '-at_install')
class TestTextileCommission(TestSaleCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product_fabric = cls.env['product.product'].create({
            'name': 'Cotton Fabric',
            'list_price': 100.0,
            'standard_price': 60.0,
            'invoice_policy': 'order',
        })
        cls.product_yarn = cls.env['product.product'].create({
            'name': 'Combed Yarn',
            'list_price': 50.0,
            'standard_price': 30.0,
            'invoice_policy': 'order',
        })
        cls.team_main = cls.env['crm.team'].create({
            'name': 'Textile Sales Team',
            'sequence': 1,
            'company_id': cls.env.company.id,
        })
        cls.sales_user_1 = cls.env['res.users'].create({
            'login': 'commission_sales_1',
            'partner_id': cls.env['res.partner'].create({
                'name': 'Sales Rep 1',
                'email': 'rep1@example.com',
            }).id,
            'group_ids': [Command.set(cls.env.ref('sales_team.group_sale_salesman').ids)],
        })
        cls.sales_user_2 = cls.env['res.users'].create({
            'login': 'commission_sales_2',
            'partner_id': cls.env['res.partner'].create({
                'name': 'Sales Rep 2',
                'email': 'rep2@example.com',
            }).id,
            'group_ids': [Command.set(cls.env.ref('sales_team.group_sale_salesman').ids)],
        })
        cls.manager_user = cls.env['res.users'].create({
            'login': 'commission_manager_1',
            'partner_id': cls.env['res.partner'].create({
                'name': 'Sales Manager 1',
                'email': 'mgr1@example.com',
            }).id,
            'group_ids': [Command.set(cls.env.ref('sales_team.group_sale_manager').ids)],
        })

    def _create_post_invoice(self, order):
        invoice = order._create_invoices()
        invoice.invoice_date = order.date_order.date()
        invoice.action_post()
        return invoice

    def _pay_invoice(self, invoice, amount=None):
        ctx = {'active_model': 'account.move', 'active_ids': invoice.ids}
        vals = {'payment_date': invoice.invoice_date}
        if amount is not None:
            vals['amount'] = amount
        wizard = self.env['account.payment.register'].with_context(**ctx).create(vals)
        wizard.action_create_payments()

    @freeze_time('2026-02-15')
    def test_01_plan_targets_and_constraints(self):
        plan = self.env['sale.commission.plan'].create({
            'name': 'Target Lifecycle Plan',
            'date_from': '2026-01-01',
            'date_to': '2026-12-31',
            'periodicity': 'quarter',
        })
        self.assertEqual(len(plan.target_ids), 4)
        plan.target_ids[0].amount = 10000
        plan.date_to = '2027-06-30'
        self.assertEqual(len(plan.target_ids), 6)
        self.assertEqual(plan.target_ids.sorted('date_from')[0].amount, 10000)

        plan.date_to = '2026-06-30'
        self.assertEqual(len(plan.target_ids), 2)
        self.assertEqual(plan.target_ids.sorted('date_from').mapped('name'), ['2026 Q1', '2026 Q2'])

        plan.periodicity = 'month'
        self.assertEqual(len(plan.target_ids), 6)

        with self.assertRaises(ValidationError):
            self.env['sale.commission.plan'].create({
                'name': 'Team Required Plan',
                'user_type': 'team',
            })

        tiered = self.env['sale.commission.plan'].create({
            'name': 'Tiered 0% Constraint',
            'type': 'target',
            'commission_amount': 1000,
        })
        zero_tier = tiered.target_commission_ids.filtered(lambda t: t.target_rate == 0)
        self.assertTrue(zero_tier)
        with self.assertRaises(ValidationError):
            tiered.target_commission_ids = [Command.unlink(zero_tier.id)]

    @freeze_time('2026-02-15')
    def test_02_linear_all_rule_types_and_credit_note(self):
        plan = self.env['sale.commission.plan'].create({
            'name': '2026 Linear Plan',
            'date_from': '2026-01-01',
            'date_to': '2026-12-31',
            'periodicity': 'quarter',
            'type': 'achieve',
            'user_type': 'person',
            'achievement_ids': [
                Command.create({'type': 'amount_invoiced', 'rate': 0.05}),
                Command.create({'type': 'amount_sold', 'product_id': self.product_fabric.id, 'rate': 0.10}),
                Command.create({'type': 'qty_sold', 'product_id': self.product_fabric.id, 'rate': 2.0}),
                Command.create({'type': 'amount_paid', 'rate': 0.03}),
                Command.create({'type': 'margin', 'rate': 0.15}),
            ],
            'user_ids': [Command.create({'user_id': self.sales_user_1.id, 'date_from': '2026-01-01'})],
        })
        plan.action_approve()

        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'user_id': self.sales_user_1.id,
            'date_order': '2026-02-15 10:00:00',
            'order_line': [Command.create({
                'product_id': self.product_fabric.id,
                'product_uom_qty': 10,
                'price_unit': 100.0,
                'tax_ids': [Command.clear()],
            })],
        })
        order.action_confirm()
        order.date_order = '2026-02-15 10:00:00'

        invoice = self._create_post_invoice(order)
        self._pay_invoice(invoice)

        # SQL reconcile write_date uses PostgreSQL clock; align it to frozen Q1 date for deterministic period check
        reconcile_ids = invoice.line_ids.mapped('full_reconcile_id').ids
        if reconcile_ids:
            self.env.cr.execute(
                'UPDATE account_full_reconcile SET write_date = %s WHERE id IN %s',
                ('2026-02-15 10:00:00', tuple(reconcile_ids)),
            )

        self.env['sale.commission.achievement.report']._pre_achievement_operation()
        q1_comm = self.env['sale.commission.report'].search([
            ('plan_id', '=', plan.id),
            ('user_id', '=', self.sales_user_1.id),
            ('date_to', '=', '2026-03-31'),
        ])
        # SO: 10%*1000 (100) + 2*10 (20) + 15%*400 (60) = 180
        # Invoice: 5%*1000 (50) + Paid in full: 3%*1000 (30) = 80
        # Total = 260
        self.assertAlmostEqual(q1_comm.achieved, 260.0)
        self.assertAlmostEqual(q1_comm.commission, 260.0)

        # Reverse invoice via credit note
        reversal = self.env['account.move.reversal'].with_context(
            active_model='account.move', active_ids=invoice.ids,
        ).create({
            'journal_id': invoice.journal_id.id,
            'date': '2026-02-15',
        })
        rev_res = reversal.reverse_moves()
        credit_note = self.env['account.move'].browse(rev_res['res_id'])
        credit_note.action_post()

        self.env['sale.commission.achievement.report']._pre_achievement_operation()
        q1_comm = self.env['sale.commission.report'].search([
            ('plan_id', '=', plan.id),
            ('user_id', '=', self.sales_user_1.id),
            ('date_to', '=', '2026-03-31'),
        ])
        # Unpaid credit note cancels the 5% invoiced rule (-50) -> 260 - 50 = 210
        self.assertAlmostEqual(q1_comm.achieved, 210.0)

        # Verify action_achievement_detail returns achievement report lines
        detail_action = q1_comm.action_achievement_detail()
        self.assertEqual(detail_action['res_model'], 'sale.commission.achievement.report')

    @freeze_time('2026-02-15')
    def test_03_tiered_interpolation_and_payment_grouping(self):
        plan = self.env['sale.commission.plan'].create({
            'name': '2026 Tiered Plan',
            'date_from': '2026-01-01',
            'date_to': '2026-12-31',
            'periodicity': 'quarter',
            'type': 'target',
            'user_type': 'person',
            'commission_amount': 1000,
            'achievement_ids': [Command.create({'type': 'amount_invoiced', 'rate': 1.0})],
            'user_ids': [Command.create({'user_id': self.sales_user_1.id, 'date_from': '2026-01-01'})],
        })
        plan.target_commission_ids = [
            Command.clear(),
            Command.create({'target_rate': 0.0, 'amount': 0}),
            Command.create({'target_rate': 0.5, 'amount': 0}),
            Command.create({'target_rate': 1.0, 'amount': 1000, 'amount_rate': 1.0}),
            Command.create({'target_rate': 1.5, 'amount': 2000, 'amount_rate': 2.0}),
        ]
        q1 = plan.target_ids.sorted('date_from')[0]
        q1.amount = 10000
        plan.action_approve()

        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'user_id': self.sales_user_1.id,
            'order_line': [Command.create({
                'product_id': self.product_fabric.id,
                'product_uom_qty': 75,
                'price_unit': 100.0,
                'tax_ids': [Command.clear()],
            })],
        })
        order.action_confirm()
        order.date_order = '2026-02-15 10:00:00'
        self._create_post_invoice(order)

        self.env['sale.commission.achievement.report']._pre_achievement_operation()
        q1_row = self.env['sale.commission.report'].search([
            ('plan_id', '=', plan.id),
            ('user_id', '=', self.sales_user_1.id),
            ('date_to', '=', '2026-03-31'),
        ])
        self.assertAlmostEqual(q1_row.achieved, 7500.0)
        self.assertAlmostEqual(q1_row.achieved_rate, 0.75)
        self.assertAlmostEqual(q1_row.commission, 500.0)

        # Add another invoice in Q1 to hit 125% -> 1500
        order2 = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'user_id': self.sales_user_1.id,
            'order_line': [Command.create({
                'product_id': self.product_fabric.id,
                'product_uom_qty': 50,
                'price_unit': 100.0,
                'tax_ids': [Command.clear()],
            })],
        })
        order2.action_confirm()
        order2.date_order = '2026-02-16 10:00:00'
        self._create_post_invoice(order2)

        self.env['sale.commission.achievement.report']._pre_achievement_operation()
        q1_row = self.env['sale.commission.report'].search([
            ('plan_id', '=', plan.id),
            ('user_id', '=', self.sales_user_1.id),
            ('date_to', '=', '2026-03-31'),
        ])
        self.assertAlmostEqual(q1_row.achieved, 12500.0)
        self.assertAlmostEqual(q1_row.achieved_rate, 1.25)
        self.assertAlmostEqual(q1_row.commission, 1500.0)

    @freeze_time('2026-02-15')
    def test_04_team_dynamic_adjustments_and_forecast(self):
        sub_plan = self.env['sale.commission.plan'].create({
            'name': 'Rep Static Plan',
            'date_from': '2026-01-01',
            'date_to': '2026-12-31',
            'periodicity': 'quarter',
            'type': 'target',
            'user_type': 'person',
            'commission_amount': 500,
            'achievement_ids': [Command.create({'type': 'amount_invoiced', 'rate': 1.0})],
            'user_ids': [Command.create({'user_id': self.sales_user_1.id, 'date_from': '2026-01-01'})],
        })
        sub_plan.target_ids.amount = 2000
        sub_plan.action_approve()

        mgr_plan = self.env['sale.commission.plan'].create({
            'name': 'Manager Dynamic Plan',
            'date_from': '2026-01-01',
            'date_to': '2026-12-31',
            'periodicity': 'quarter',
            'type': 'achieve',
            'user_type': 'person',
            'dynamic_plan_ids': [Command.link(sub_plan.id)],
            'achievement_ids': [Command.create({'type': 'amount_invoiced', 'rate': 0.1})],
            'user_ids': [Command.create({
                'user_id': self.manager_user.id,
                'date_from': '2026-01-01',
                'user_ids': [Command.link(self.sales_user_1.id)],
            })],
        })
        mgr_plan.action_approve()

        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'user_id': self.sales_user_1.id,
            'team_id': self.team_main.id,
            'order_line': [Command.create({
                'product_id': self.product_yarn.id,
                'product_uom_qty': 20,
                'price_unit': 50.0,
                'tax_ids': [Command.clear()],
            })],
        })
        order.action_confirm()
        order.date_order = '2026-02-15 10:00:00'
        self._create_post_invoice(order)

        # Manual adjustment transferring 200 from sales_user_1 on sub_plan to manager on mgr_plan
        self.env['sale.commission.achievement'].create({
            'date': '2026-02-15',
            'achieved': 200.0,
            'add_user_id': self.manager_user.id,
            'add_plan_id': mgr_plan.id,
            'reduce_user_id': self.sales_user_1.id,
            'reduce_plan_id': sub_plan.id,
            'note': 'Manager split bonus',
        })

        self.env['sale.commission.achievement.report']._pre_achievement_operation()
        mgr_q1 = self.env['sale.commission.report'].search([
            ('plan_id', '=', mgr_plan.id),
            ('user_id', '=', self.manager_user.id),
            ('date_to', '=', '2026-03-31'),
        ])
        self.assertAlmostEqual(mgr_q1.target_amount, 2000.0)
        # 10% * 1000 + 200 adjustment = 300
        self.assertAlmostEqual(mgr_q1.achieved, 300.0)

        # Inline forecast edit should store forecast without altering commission
        mgr_q1.write({'forecast': 1500.0, 'notes': 'Expected Q1 finish'})
        self.assertEqual(mgr_q1.forecast_id.amount, 1500.0)
        self.assertEqual(mgr_q1.forecast_id.notes, 'Expected Q1 finish')

        # Conflict detection wizard check
        conflict_plan = mgr_plan.copy({'name': 'Conflict Plan'})
        wizard = self.env['sale.commission.plan.issue.wizard'].with_context(
            active_ids=[mgr_plan.id, conflict_plan.id],
        ).create({})
        self.assertTrue(wizard.issue_user_ids.filtered(lambda i: i.issue_type == 'overlap'))

        # Non-member forecast guard
        with self.assertRaises(ValidationError):
            self.env['sale.commission.plan.target.forecast'].create({
                'plan_id': sub_plan.id,
                'target_id': sub_plan.target_ids[0].id,
                'user_id': self.sales_user_2.id,
                'amount': 100.0,
            })

    @freeze_time('2026-02-15')
    def test_05_team_plan_category_qty_invoiced_and_export(self):
        parent_cat = self.env['product.category'].create({'name': 'Textiles'})
        child_cat = self.env['product.category'].create({'name': 'Finished', 'parent_id': parent_cat.id})
        self.product_fabric.categ_id = child_cat

        team_plan = self.env['sale.commission.plan'].create({
            'name': 'Team Category Plan',
            'date_from': '2026-01-01',
            'date_to': '2026-12-31',
            'periodicity': 'quarter',
            'type': 'target',
            'user_type': 'team',
            'team_id': self.team_main.id,
            'commission_amount': 800,
            'achievement_ids': [
                Command.create({'type': 'qty_invoiced', 'product_categ_id': parent_cat.id, 'rate': 10.0}),
            ],
            'user_ids': [Command.create({'user_id': self.manager_user.id, 'date_from': '2026-01-01'})],
        })
        # Merge Q1 and Q2 onto the same payment_date to verify payout grouping & ct multiplier
        q1, q2 = team_plan.target_ids.sorted('date_from')[:2]
        q1.write({'amount': 100, 'payment_date': '2026-06-30'})
        q2.write({'amount': 100, 'payment_date': '2026-06-30'})
        self.assertAlmostEqual(q1.payment_amount, 200.0)
        team_plan.action_approve()

        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'user_id': self.sales_user_2.id,
            'team_id': self.team_main.id,
            'order_line': [
                Command.create({
                    'product_id': self.product_fabric.id,
                    'product_uom_qty': 20,
                    'price_unit': 100.0,
                    'tax_ids': [Command.clear()],
                }),
                Command.create({
                    'product_id': self.product_yarn.id,
                    'product_uom_qty': 5,
                    'price_unit': 50.0,
                    'tax_ids': [Command.clear()],
                }),
            ],
        })
        order.action_confirm()
        order.date_order = '2026-02-15 10:00:00'
        self._create_post_invoice(order)

        self.env['sale.commission.achievement.report']._pre_achievement_operation()
        grouped = self.env['sale.commission.report'].search([
            ('plan_id', '=', team_plan.id),
            ('user_id', '=', self.manager_user.id),
            ('payment_date', '=', '2026-06-30'),
        ])
        # Only 20 units of Finished (child of Textiles) match -> 20 * 10 = 200
        # Combined Q1+Q2 target = 200 -> 100% rate -> 800 * 2 periods = 1600
        self.assertAlmostEqual(grouped.achieved, 200.0)
        self.assertAlmostEqual(grouped.target_amount, 200.0)
        self.assertAlmostEqual(grouped.commission, 1600.0)

        from odoo.addons.textile_commission.controllers.main import SaleCommissionTargetExportController
        rows = SaleCommissionTargetExportController()._generate_rows(team_plan.target_commission_ids)
        self.assertEqual(rows[0][0], 0.0)
        self.assertEqual(rows[-1][0], 100.0)
        self.assertAlmostEqual(rows[-1][1], 800.0)

        # Verify Textile Management settings toggle and menu placement
        settings = self.env['res.config.settings'].create({})
        self.assertIn('module_textile_commission', settings._fields)
        self.assertTrue(settings.module_textile_commission)
        comm_menu = self.env.ref('textile_commission.menu_sale_commission')
        self.assertEqual(comm_menu.parent_id, self.env.ref('textile_base.textile_menu_root'))

