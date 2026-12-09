from odoo.addons.mrp_subcontracting.tests.common import TestMrpSubcontractingCommon
from odoo.addons.stock_account.tests.common import TestStockValuationCommon
from odoo import Command, fields
from odoo.tests import Form, tagged


@tagged('post_install', '-at_install')
class TestSubcontractCost(TestMrpSubcontractingCommon, TestStockValuationCommon):
    _test_user_groups = ('stock.group_stock_user', 'stock.group_stock_manager',
                         'account.group_account_invoice', 'account.group_account_manager',
                         'purchase.group_purchase_user', 'mrp.group_mrp_manager')
    _test_user_name = 'Subcontract Cost Test User'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        account = cls.env['account.account'].create({
            'name': 'Subcontract Production', 'code': 'SUBC01', 'account_type': 'asset_current',
        })
        cls.env['stock.location'].search([
            ('usage', '=', 'production'), ('company_id', '=', cls.company.id),
        ]).valuation_account_id = account
        cls.comp1.standard_price = 10
        cls.comp2.standard_price = 20

    def test_subcontract_charge_is_already_in_total(self):
        (self.comp1 | self.comp2 | self.finished).sudo().categ_id = self.category_fifo_auto
        self._make_in_move(self.comp1, 10, unit_cost=10, location_dest_id=self.env.company.subcontracting_location_id.id)
        self._make_in_move(self.comp2, 10, unit_cost=20, location_dest_id=self.env.company.subcontracting_location_id.id)
        receipt = self._make_in_move(self.finished, 1, unit_cost=30, create_picking=True,
                                     partner_id=self.subcontractor_partner1.id)
        order = receipt.picking_id._get_subcontract_production()
        self.assertEqual(order.textile_material_cost, 30)
        self.assertEqual(order.textile_subcontract_charge, 30)
        self.assertEqual(order.textile_extra_cost, 30)
        self.assertEqual(order.textile_total_cost, 60)
        self.assertEqual(order.move_finished_ids.value, 60)

    def test_standard_cost_reports_subcontract_cost_without_changing_standard_value(self):
        (self.comp1 | self.comp2 | self.finished).sudo().categ_id = self.category_standard
        self.finished.sudo().standard_price = 50
        self._make_in_move(self.comp1, 1, unit_cost=10, location_dest_id=self.env.company.subcontracting_location_id.id)
        self._make_in_move(self.comp2, 1, unit_cost=20, location_dest_id=self.env.company.subcontracting_location_id.id)
        receipt = self._make_in_move(self.finished, 1, unit_cost=30, create_picking=True,
                                     partner_id=self.subcontractor_partner1.id)
        order = receipt.picking_id._get_subcontract_production()
        self.assertEqual(order.textile_material_cost, 30)
        self.assertEqual(order.textile_subcontract_charge, 30)
        self.assertEqual(order.textile_total_cost, 60)
        self.assertEqual(order.move_finished_ids.value, 50)

    def test_standard_cost_subcontract_receipt_backorder(self):
        (self.comp1 | self.comp2 | self.finished).sudo().categ_id = self.category_standard
        self.finished.sudo().standard_price = 50
        self._make_in_move(self.comp1, 2, unit_cost=10, location_dest_id=self.env.company.subcontracting_location_id.id)
        self._make_in_move(self.comp2, 2, unit_cost=20, location_dest_id=self.env.company.subcontracting_location_id.id)
        receipt = self.env['stock.picking'].create({
            'picking_type_id': self.picking_type_in.id, 'partner_id': self.subcontractor_partner1.id,
            'move_ids': [Command.create({'product_id': self.finished.id, 'product_uom_qty': 2, 'price_unit': 30})],
        })
        receipt.action_confirm()
        receipt.move_ids.quantity = 1
        action = receipt.button_validate()
        if isinstance(action, dict):
            Form.from_action(self.env, action).save().process()
        backorder = receipt.backorder_ids
        self.assertTrue(backorder)
        backorder.move_ids.quantity = 1
        action = backorder.button_validate()
        if isinstance(action, dict):
            Form.from_action(self.env, action).save().process()
        orders = self.env['mrp.production'].search([('bom_id', '=', self.bom.id), ('state', '=', 'done')])
        self.assertEqual(len(orders), 2)
        self.assertAlmostEqual(sum(orders.mapped('textile_subcontract_charge')), 60, places=2)
        self.assertAlmostEqual(sum(orders.mapped('textile_total_cost')), 120, places=2)
        self.assertAlmostEqual(sum(orders.move_finished_ids.mapped('value')), 100, places=2)

    def test_later_vendor_bill_is_shown_as_a_separate_comparison(self):
        (self.comp1 | self.comp2 | self.finished).sudo().categ_id = self.category_standard
        self.finished.sudo().standard_price = 50
        self._make_in_move(self.comp1, 1, unit_cost=10, location_dest_id=self.env.company.subcontracting_location_id.id)
        self._make_in_move(self.comp2, 1, unit_cost=20, location_dest_id=self.env.company.subcontracting_location_id.id)
        purchase = self.env['purchase.order'].create({
            'partner_id': self.subcontractor_partner1.id,
            'order_line': [Command.create({'name': self.finished.name, 'product_id': self.finished.id,
                                           'product_uom_qty': 1, 'uom_id': self.finished.uom_id.id,
                                           'price_unit': 100})],
        })
        purchase.button_confirm()
        receipt = purchase.picking_ids
        receipt.move_ids.picked = True
        receipt.button_validate()
        order = receipt._get_subcontract_production()
        self.assertEqual(order.textile_subcontract_charge, 100)
        self.assertEqual(order.move_finished_ids.value, 50)
        purchase.action_create_invoice()
        bill = purchase.invoice_ids
        bill.invoice_line_ids.price_unit = 150
        bill.invoice_date = fields.Date.today()
        bill.action_post()
        order.invalidate_recordset()
        self.assertTrue(order.textile_subcontract_source_available)
        self.assertEqual(order.textile_subcontract_current_charge, 150)
        self.assertEqual(order.textile_subcontract_source_difference, 50)
        self.assertEqual(order.textile_subcontract_charge, 100)
        self.assertEqual(order.textile_subcontract_updated_total, order.textile_management_total_cost + 50)
        self.assertEqual(order.textile_subcontract_updated_main, order.textile_management_main_cost + 50)
        # Odoo's subcontracting purchase bridge applies the later bill's
        # 50 difference to this finished move even for standard-cost products.
        self.assertEqual(order.move_finished_ids.value, 100)
        credit_note = self._refund(bill)
        self.assertEqual(credit_note.state, 'posted')
        order.invalidate_recordset()
        self.assertFalse(order.textile_subcontract_source_available)

    def test_foreign_currency_bill_comparison_uses_company_currency(self):
        self.env.user.sudo().write({'group_ids': [Command.link(self.env.ref('base.group_multi_currency').id)]})
        (self.comp1 | self.comp2 | self.finished).sudo().categ_id = self.category_standard
        self.finished.sudo().standard_price = 50
        foreign = self.env['res.currency'].sudo().create({'name': 'TCX', 'symbol': 'TCX'})
        self.env['res.currency.rate'].sudo().create({
            'name': '2023-01-01', 'company_rate': 2.0, 'currency_id': foreign.id,
            'company_id': self.env.company.id,
        })
        self._make_in_move(self.comp1, 1, unit_cost=10, location_dest_id=self.env.company.subcontracting_location_id.id)
        self._make_in_move(self.comp2, 1, unit_cost=20, location_dest_id=self.env.company.subcontracting_location_id.id)
        purchase = self.env['purchase.order'].create({
            'partner_id': self.subcontractor_partner1.id, 'currency_id': foreign.id,
            'order_line': [Command.create({'name': self.finished.name, 'product_id': self.finished.id,
                                           'product_uom_qty': 1, 'uom_id': self.finished.uom_id.id,
                                           'price_unit': 100})],
        })
        purchase.button_confirm()
        receipt = purchase.picking_ids
        receipt.move_ids.picked = True
        receipt.button_validate()
        order = receipt._get_subcontract_production()
        purchase.action_create_invoice()
        bill = purchase.invoice_ids
        bill.invoice_line_ids.price_unit = 140
        bill.invoice_date = fields.Date.today()
        bill.action_post()
        order.invalidate_recordset()
        self.assertTrue(order.textile_subcontract_source_available)
        self.assertAlmostEqual(order.textile_subcontract_current_charge, 70, places=2)
        self.assertAlmostEqual(order.textile_subcontract_source_difference, 20, places=2)

    def test_partial_credit_keeps_remaining_bill_and_purchase_value(self):
        (self.comp1 | self.comp2 | self.finished).sudo().categ_id = self.category_standard
        self.finished.sudo().standard_price = 50
        for component, price in ((self.comp1, 10), (self.comp2, 20)):
            self._make_in_move(component, 2, unit_cost=price,
                               location_dest_id=self.env.company.subcontracting_location_id.id)
        purchase = self.env['purchase.order'].create({
            'partner_id': self.subcontractor_partner1.id,
            'order_line': [Command.create({'name': self.finished.name, 'product_id': self.finished.id,
                                           'product_uom_qty': 2, 'uom_id': self.finished.uom_id.id,
                                           'price_unit': 100})],
        })
        purchase.button_confirm()
        receipt = purchase.picking_ids
        receipt.move_ids.quantity = 2
        receipt.move_ids.picked = True
        receipt.button_validate()
        order = receipt._get_subcontract_production()
        purchase.action_create_invoice()
        bill = purchase.invoice_ids
        bill.invoice_line_ids.price_unit = 150
        bill.invoice_date = fields.Date.today()
        bill.action_post()
        self.assertEqual(bill.invoice_line_ids.quantity, 2)
        credit = self._refund(bill, quantity=1)
        self.assertEqual(credit.invoice_line_ids.quantity, 1)
        order.invalidate_recordset()
        receipt_move = receipt.move_ids
        finished_qty = sum(order.move_finished_ids.mapped('quantity'))
        billed = receipt_move.with_context(valuation_without_extra=True)._get_value_from_account_move(finished_qty)
        quoted = receipt_move._get_value_from_quotation(finished_qty - billed['quantity'])
        self.assertTrue(order.textile_subcontract_source_available,
                        'Finished quantity: %s; bill valuation: %s; quotation valuation: %s' %
                        (finished_qty, billed, quoted))
        # One unit remains invoiced at 150; the other uses the PO's 100.
        self.assertAlmostEqual(order.textile_subcontract_current_charge, 250, places=2)
        self.assertAlmostEqual(order.textile_subcontract_source_difference, 50, places=2)

    def test_subcontract_bill_in_dozen_is_compared_in_product_units(self):
        (self.comp1 | self.comp2 | self.finished).sudo().categ_id = self.category_standard
        self.finished.sudo().standard_price = 50
        for component, price in ((self.comp1, 10), (self.comp2, 20)):
            self._make_in_move(component, 12, unit_cost=price,
                               location_dest_id=self.env.company.subcontracting_location_id.id)
        purchase = self.env['purchase.order'].create({
            'partner_id': self.subcontractor_partner1.id,
            'order_line': [Command.create({'name': self.finished.name, 'product_id': self.finished.id,
                                           'product_uom_qty': 1, 'uom_id': self.env.ref('uom.product_uom_dozen').id,
                                           'price_unit': 1200})],
        })
        purchase.button_confirm()
        receipt = purchase.picking_ids
        receipt.move_ids.picked = True
        receipt.button_validate()
        order = receipt._get_subcontract_production()
        purchase.action_create_invoice()
        bill = purchase.invoice_ids
        bill.invoice_line_ids.price_unit = 1800
        bill.invoice_date = fields.Date.today()
        bill.action_post()
        order.invalidate_recordset()
        self.assertTrue(order.textile_subcontract_source_available)
        self.assertAlmostEqual(order.textile_subcontract_current_charge, 1800, places=2)
        self.assertAlmostEqual(order.textile_subcontract_source_difference, 600, places=2)
