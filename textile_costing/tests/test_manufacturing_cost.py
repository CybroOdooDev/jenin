from odoo.addons.mrp_account.tests.common import TestBomPriceOperationCommon
from odoo.exceptions import UserError, ValidationError
from odoo import Command
from psycopg2.errors import UniqueViolation


class TestTextileManufacturingCost(TestBomPriceOperationCommon):
    _test_user_groups = (
        'mrp.group_mrp_user',
        'mrp.group_mrp_routings',
        'stock.group_stock_manager',
        'account.group_account_invoice',
    )
    _test_user_name = 'Cost Test User'

    def test_new_order_without_stock_moves(self):
        mo = self.env['mrp.production'].new({})
        self.assertFalse(mo.move_finished_ids)
        self.assertEqual(mo.textile_main_cost, 0)
        self.assertEqual(mo.textile_unit_cost, 0)

    def test_additional_cost_is_allocated_for_reporting_only(self):
        self._make_in_move(self.glass, 1, 10)
        mo = self._create_mo(self.bom_1, 1)
        self._produce(mo)
        mo.button_mark_done()
        mo = mo.sudo()
        stock_value = mo.textile_valuation
        original_total = mo.textile_total_cost
        original_main = mo.textile_main_cost
        self.env['textile.manufacturing.additional.cost'].sudo().create({
            'production_id': mo.id, 'category': 'utilities', 'description': 'Factory electricity', 'amount': 100,
        })
        mo.invalidate_recordset()
        self.assertEqual(mo.textile_additional_cost_total, 100)
        self.assertAlmostEqual(mo.textile_management_total_cost, original_total + 100, places=2)
        self.assertAlmostEqual(mo.textile_management_main_cost, original_main + 87, places=2)
        self.assertEqual(mo.textile_valuation, stock_value)

    def test_additional_cost_rejects_duplicate_bill_line(self):
        mo = self._create_mo(self.bom_1, 1, confirm=False)
        bill = self._create_bill(self.glass, quantity=1, price_unit=10)
        bill_line = bill.invoice_line_ids[:1]
        Costs = self.env['textile.manufacturing.additional.cost'].sudo()
        values = {'production_id': mo.id, 'category': 'utilities', 'description': 'Electricity',
                  'amount': 10, 'source_bill_line_id': bill_line.id}
        Costs.create(values)
        with self.assertRaises(UniqueViolation), self.cr.savepoint():
            Costs.create(values)

    def test_bill_line_allocation_is_limited_across_orders(self):
        first = self._create_mo(self.bom_1, 1, confirm=False)
        second = self._create_mo(self.bom_1, 1, confirm=False)
        bill = self._create_bill(self.glass, quantity=1, price_unit=10)
        Costs = self.env['textile.manufacturing.additional.cost'].sudo()
        values = {'production_id': first.id, 'category': 'utilities', 'description': 'Electricity',
                  'amount': 6, 'source_bill_line_id': bill.invoice_line_ids[:1].id}
        first_cost = Costs.create(values)
        values.update(production_id=second.id, amount=4)
        second_cost = Costs.create(values)
        self.assertEqual(bill.sudo().textile_manufacturing_cost_ids, first_cost | second_cost)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            second_cost.write({'amount': 5})
        first_cost.write({'amount': 5})
        second_cost.write({'amount': 5})
        with self.assertRaises(UserError), self.cr.savepoint():
            bill.button_draft()

    def test_rework_link_and_separate_completed_cost(self):
        self._make_in_move(self.glass, 2, 10)
        original = self._create_mo(self.bom_1, 1)
        rework = self._create_mo(self.bom_1, 1)
        rework.textile_rework_of_id = original
        self.assertEqual(original.textile_rework_cost, 0)
        self._produce(rework)
        rework.button_mark_done()
        original.invalidate_recordset()
        self.assertEqual(original.textile_rework_order_ids, rework)
        self.assertAlmostEqual(original.textile_rework_cost, rework.textile_total_cost, places=2)
        with self.assertRaises(ValidationError), self.cr.savepoint():
            original.textile_rework_of_id = rework

    def test_rework_consumes_original_finished_product_without_rollup(self):
        self.dining_table.sudo().categ_id = self.category_standard
        self._make_in_move(self.glass, 1, 10)
        original = self._create_mo(self.bom_1, 1)
        self._produce(original)
        original.button_mark_done()
        original_cost = original.textile_total_cost

        reworked_product = self.env['product.product'].sudo().create({
            'name': 'Reworked Product', 'is_storable': True, 'standard_price': 0,
            'categ_id': self.category_standard.id,
        })
        rework_bom = self.env['mrp.bom'].sudo().create({
            'product_id': reworked_product.id, 'product_tmpl_id': reworked_product.product_tmpl_id.id,
            'product_qty': 1, 'uom_id': reworked_product.uom_id.id, 'type': 'normal',
            'bom_line_ids': [Command.create({
                'product_id': self.dining_table.id, 'product_qty': 1, 'uom_id': self.dining_table.uom_id.id,
            })],
        })
        rework = self._create_mo(rework_bom, 1)
        rework.textile_rework_of_id = original
        self._produce(rework)
        rework.button_mark_done()
        original.invalidate_recordset()
        rework.invalidate_recordset()
        carried_move = rework.move_raw_ids.filtered(lambda move: move.product_id == self.dining_table and move.state == 'done')
        self.assertTrue(carried_move)
        self.assertAlmostEqual(rework.textile_material_cost, abs(sum(carried_move.mapped('value'))), places=2)
        self.assertAlmostEqual(original.textile_rework_cost, rework.textile_total_cost, places=2)
        self.assertAlmostEqual(original.textile_total_cost, original_cost, places=2)
        carried_value = abs(sum(carried_move.mapped('value')))
        self.assertAlmostEqual(original.textile_rework_carried_value, carried_value, places=2)
        self.assertAlmostEqual(original.textile_rework_combined_cost,
                               original_cost + rework.textile_total_cost - carried_value, places=2)
        # A product match alone does not establish which order supplied it.
        original = original.sudo()
        rework = rework.sudo()
        self.assertFalse(original.textile_rework_reporting_available)
        self.env['textile.manufacturing.additional.cost'].sudo().create([
            {'production_id': original.id, 'description': 'Original overhead', 'amount': 3},
            {'production_id': rework.id, 'description': 'Rework overhead', 'amount': 2},
        ])
        finished = original.move_finished_ids.filtered(
            lambda move: move.product_id == original.product_id and move.state == 'done')
        carried_move.sudo().write({'move_orig_ids': [Command.link(finished.id)]})
        original.invalidate_recordset()
        self.assertTrue(original.textile_rework_reporting_available)
        self.assertAlmostEqual(original.textile_rework_reporting_total,
                               original_cost + rework.textile_total_cost - carried_value + 5, places=2)

    def test_separate_scrap_value_is_not_added_to_production_cost(self):
        self._make_in_move(self.glass, 2, 10)
        mo = self._create_mo(self.bom_1, 1)
        self._produce(mo)
        mo.button_mark_done()
        before = mo.textile_total_cost
        scrap = self.env['stock.move'].create({
            'is_scrap': True, 'production_id': mo.id, 'product_id': self.glass.id,
            'location_id': self.warehouse.lot_stock_id.id,
            'location_dest_id': self.company.scrap_location_id.id,
            'quantity': 1, 'company_id': self.company.id,
        })
        scrap._action_scrap()
        mo.invalidate_recordset()
        self.assertEqual(scrap.state, 'done')
        self.assertAlmostEqual(mo.textile_scrap_move_value, abs(scrap.value), places=2)
        self.assertAlmostEqual(mo.textile_total_cost, before, places=2)

    def test_confirmation_saves_estimate(self):
        mo = self._create_mo(self.bom_1, 1, confirm=False)
        expected = mo.textile_estimated_cost
        expected_unit = mo.textile_estimated_unit_cost
        mo.action_confirm()
        self.assertTrue(mo.textile_baseline_recorded_at)
        self.assertEqual(mo.textile_baseline_cost, expected)
        self.assertEqual(mo.textile_baseline_unit_cost, expected_unit)
        self.assertEqual(mo.textile_baseline_uom_id, mo.product_id.uom_id)
        self.bom_1.sudo().write({'extra_cost': self.bom_1.extra_cost + 100})
        self.assertEqual(mo.textile_baseline_cost, expected)

    def test_bom_extra_cost_shows_planned_and_completed_amounts(self):
        self.bom_1.sudo().extra_cost = 7
        order = self._create_mo(self.bom_1, 2, confirm=False)
        self.assertEqual(order.textile_bom_extra_unit_cost, 7)
        self.assertEqual(order.textile_planned_bom_extra_cost, 14)
        self.assertEqual(order.extra_cost, 7)
        self.assertEqual(order.textile_extra_cost, 0)
        self.bom_1.sudo().extra_cost = 9
        order.invalidate_recordset()
        self.assertEqual(order.textile_bom_extra_unit_cost, 9)
        self.assertEqual(order.textile_planned_bom_extra_cost, 18)
        self.assertEqual(order.extra_cost, 7)
        self._make_in_move(self.glass, 2, 10)
        order.action_confirm()
        self._produce(order)
        order.button_mark_done()
        order.invalidate_recordset()
        self.assertEqual(order.textile_extra_cost, 14)

    def test_completed_order_allocation_and_valuation(self):
        self._make_in_move(self.glass, 1, 10)
        mo = self._create_mo(self.bom_1, 1)
        self._produce(mo)
        mo.button_mark_done()
        byproducts = mo.move_byproduct_ids.filtered(lambda m: m.state == 'done' and m._get_valued_qty())
        share = sum(byproducts.mapped('cost_share')) / 100
        self.assertAlmostEqual(mo.textile_main_cost, mo.textile_total_cost * (1 - share), places=2)
        self.assertAlmostEqual(mo.textile_byproduct_cost + mo.textile_main_cost, mo.textile_total_cost, places=2)
        main_moves = mo.move_finished_ids.filtered(lambda m: m.state == 'done' and m.product_id == mo.product_id)
        self.assertAlmostEqual(mo.textile_valuation, sum(main_moves.mapped('value')), places=2)
        self.assertAlmostEqual(mo.textile_valuation_difference, mo.textile_valuation - mo.textile_main_cost, places=2)
        self.assertTrue(mo.textile_variance_available)
        self.assertAlmostEqual(mo.textile_unit_cost_variance, mo.textile_unit_cost - mo.textile_estimated_unit_cost, places=2)

    def test_no_completed_output_has_no_allocated_unit_cost(self):
        mo = self._create_mo(self.bom_1, 1)
        self.assertEqual(mo.textile_main_cost, 0)
        self.assertEqual(mo.textile_unit_cost, 0)
        self.assertFalse(mo.textile_variance_available)

    def test_completed_order_without_byproduct_share(self):
        self._make_in_move(self.glass, 1, 10)
        mo = self._create_mo(self.bom_1, 1)
        mo.move_byproduct_ids.write({'cost_share': 0})
        self._produce(mo)
        mo.button_mark_done()
        self.assertAlmostEqual(mo.textile_byproduct_cost, 0, places=2)
        self.assertAlmostEqual(mo.textile_main_cost, mo.textile_total_cost, places=2)
        self.assertAlmostEqual(mo.textile_order_unit_cost, mo.textile_main_cost, places=2)

    def test_estimate_uses_bom_report_for_planned_quantity(self):
        mo = self._create_mo(self.bom_1, 2)
        qty = mo.uom_id._compute_quantity(mo.product_qty, mo.bom_id.uom_id, round=False)
        report = self.env['report.mrp.report_bom_structure'].with_company(mo.company_id).with_context(minimized=False)
        expected = report._get_bom_data(mo.bom_id, mo.picking_type_id.warehouse_id,
                                        product=mo.product_id, line_qty=qty, ignore_stock=True)
        self.assertAlmostEqual(mo.textile_estimated_cost, expected['bom_cost'], places=2)
        self.assertTrue(expected['operations'])
        self.assertGreater(sum(operation['bom_cost'] for operation in expected['operations']), 0)
        self.assertGreater(sum(line['cost_share'] for line in mo.bom_id.byproduct_ids), 0)
        minimized = report.with_context(minimized=True)._get_bom_data(
            mo.bom_id, mo.picking_type_id.warehouse_id, product=mo.product_id, line_qty=qty, ignore_stock=True)
        self.assertNotAlmostEqual(expected['bom_cost'], minimized['bom_cost'], places=2)
        product_qty = mo.uom_id._compute_quantity(mo.product_qty, mo.product_id.uom_id, round=False)
        self.assertAlmostEqual(mo.textile_estimated_unit_cost * product_qty, expected['bom_cost'], places=2)

    def test_estimate_per_order_unit_uses_conversion(self):
        mo = self._create_mo(self.bom_1, 1)
        product_uom = mo.product_id.uom_id
        order_uom = self.env['uom.uom'].sudo().create({
            'name': 'One thousandth of product unit',
            'relative_uom_id': product_uom.id,
            'relative_factor': 0.001,
        })
        mo.uom_id = order_uom
        expected = mo.company_id.currency_id.round(mo.textile_estimated_unit_cost * 0.001)
        self.assertEqual(mo.textile_order_estimated_unit_cost, expected)
