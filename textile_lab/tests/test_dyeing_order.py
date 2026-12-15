# -*- coding: utf-8 -*-
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .common import TextileLabCommon


@tagged('post_install', '-at_install')
class TestDyeingOrder(TextileLabCommon):

    def setUp(self):
        super().setUp()
        self.shade = self._shade()
        self.recipe = self._recipe(self.shade)
        self._add_stock(self.fabric, 100.0)
        self._add_stock(self.dye, 10.0)
        self._add_stock(self.salt, 100.0)

    def _order(self, qty=10.0, **values):
        return self.env['mrp.production'].create(dict({
            'is_dyeing_order': True, 'dye_recipe_id': self.recipe.id,
            'greige_product_id': self.fabric.id, 'product_qty': qty,
            'preparation_process_ids': [Command.set(self.env.ref('textile_lab.process_scouring').ids)],
            'finishing_process_ids': [Command.set(self.env.ref('textile_lab.process_drying').ids)],
        }, **values))

    def _component_qty(self, order, product):
        return sum(order.move_raw_ids.filtered(lambda m: m.product_id == product).mapped('product_uom_qty'))

    def _step(self, order, stage):
        return order.workorder_ids.filtered(lambda w: w.textile_stage == stage)

    def _finish(self, order, *stages):
        for stage in stages:
            step = self._step(order, stage)
            step.button_start()
            step.button_finish()

    def _to_produce(self, order, weight):
        self._finish(order, 'preparation', 'process')
        order.qc_hex = self.shade.hex_code
        order.action_qc_pass()
        self._finish(order, 'finishing')
        order.finished_weight = weight

    # -- Draft --------------------------------------------------------------

    def test_01_components_follow_the_recipe(self):
        form = Form(self.env['mrp.production'].with_context(default_is_dyeing_order=True))
        form.dye_recipe_id = self.recipe
        form.greige_product_id = self.fabric
        form.product_qty = 10.0
        form.lab_to_bulk_factor = 1.1
        order = form.save()
        self.assertAlmostEqual(self._component_qty(order, self.fabric), 10.0)
        # 2 % of 10 kg, corrected by the lab-to-bulk factor
        self.assertAlmostEqual(self._component_qty(order, self.dye), 0.22)
        # 50 g/l in 80 l; chemicals are not corrected
        self.assertAlmostEqual(self._component_qty(order, self.salt), 4.0)
        self.assertAlmostEqual(order.liquor_volume, 80.0)
        self.assertFalse(order.bom_id)

    def test_02_dyeing_catalog_lists_materials_only(self):
        other = self.env['product.product'].create({'name': 'Test Box', 'type': 'consu'})
        order = self._order()
        products = self.env['product.product'].search(order._get_product_catalog_domain())
        self.assertIn(self.dye, products)
        self.assertNotIn(other, products)

    # -- Confirm checks -----------------------------------------------------

    def test_03_recipe_must_be_approved(self):
        order = self._order(dye_recipe_id=self._recipe(self.shade, approve=False).id)
        with self.assertRaises(UserError):
            order.action_confirm()

    def test_04_greige_stock_must_cover_the_order(self):
        with self.assertRaises(UserError):
            self._order(qty=500.0).action_confirm()

    def test_05_buyer_needs_an_approved_sample(self):
        order = self._order(dye_partner_id=self.buyer.id)
        with self.assertRaises(UserError):
            order.action_confirm()
        self.env['textile.lab.dip'].create({
            'flow_type': 'buyer', 'partner_id': self.buyer.id,
            'shade_id': self.shade.id, 'state': 'approved'})
        order.action_confirm()
        self.assertEqual(order.state, 'confirmed')

    def test_06_tracked_greige_needs_a_lot_and_output_gets_one(self):
        fabric = self._material('Test Lot Fabric', tracking='lot')
        lot = self.env['stock.lot'].create({'name': 'GREIGE-1', 'product_id': fabric.id})
        self._add_stock(fabric, 20.0, lot=lot)
        order = self._order(greige_product_id=fabric.id)
        with self.assertRaises(UserError):
            order.action_confirm()
        order.greige_lot_id = lot
        order.action_confirm()
        self._to_produce(order, 9.5)
        order.button_mark_done()
        self.assertEqual(order.state, 'done')
        self.assertEqual(order.lot_producing_ids.shade_id, self.shade)
        self.assertEqual(order.move_raw_ids.move_line_ids.lot_id, lot)

    def test_07_serial_tracked_greige_is_refused(self):
        fabric = self._material('Test Serial Fabric', tracking='serial')
        with self.assertRaises(UserError):
            self._order(greige_product_id=fabric.id).action_confirm()

    # -- Variant ------------------------------------------------------------

    def test_08_confirm_creates_a_shade_variant(self):
        order = self._order()
        order.action_confirm()
        variant = order.product_id
        self.assertNotEqual(variant, self.fabric)
        self.assertEqual(variant.product_tmpl_id, self.fabric.product_tmpl_id)
        self.assertEqual(variant.default_code, 'TGF-C81E1E')
        self.assertEqual(order.product_qty, 10.0)
        self.assertEqual(
            self.fabric.product_template_attribute_value_ids.product_attribute_value_id,
            self.env.ref('textile_lab.product_attribute_value_greige'))
        self.assertEqual(self._on_hand(self.fabric), 100.0, "Existing stock stays on the greige variant")

    def test_09_same_shade_reuses_the_variant(self):
        first, second = self._order(), self._order(qty=5.0)
        first.action_confirm()
        second.action_confirm()
        self.assertEqual(first.product_id, second.product_id)

    def test_10_fabric_cannot_be_dyed_to_its_own_shade(self):
        first = self._order()
        first.action_confirm()
        self._add_stock(first.product_id, 20.0)
        with self.assertRaises(UserError):
            self._order(greige_product_id=first.product_id.id).action_confirm()

    # -- Work orders and QC -------------------------------------------------

    def test_11_work_orders_follow_the_process(self):
        order = self._order()
        order.action_confirm()
        self.assertEqual(
            order.workorder_ids.sorted('sequence').mapped('textile_stage'),
            ['preparation', 'process', 'qc', 'finishing'])
        self.assertEqual(self._step(order, 'process').workcenter_id, self.env.ref('textile_lab.workcenter_dyeing'))

    def test_12_printing_uses_the_printing_work_center(self):
        order = self._order(dye_process_type='printing')
        order.action_confirm()
        self.assertEqual(self._step(order, 'process').workcenter_id, self.env.ref('textile_lab.workcenter_printing'))

    def test_13_steps_cannot_be_skipped(self):
        order = self._order()
        order.action_confirm()
        with self.assertRaises(UserError):
            self._step(order, 'process').button_start()
        with self.assertRaises(UserError):
            self._step(order, 'finishing').button_finish()

    def test_14_steps_cannot_be_deleted_until_the_order_is_cancelled(self):
        order = self._order()
        order.action_confirm()
        with self.assertRaises(UserError):
            self._step(order, 'qc').unlink()
        order.action_cancel()
        self._step(order, 'qc').unlink()

    def test_15_qc_needs_a_matching_colour_and_passed_tests(self):
        order = self._order()
        order.action_confirm()
        self.assertFalse(order.dye_qc_reached)
        self._finish(order, 'preparation', 'process')
        self.assertTrue(order.dye_qc_open)
        with self.assertRaises(UserError):
            order.action_qc_pass()
        order.qc_hex = '#0505F5'
        with self.assertRaises(UserError):
            order.action_qc_pass()
        order.qc_hex = self.shade.hex_code
        order.action_add_qc_tests()
        with self.assertRaises(UserError):
            order.action_qc_pass()
        order.qc_fastness_ids.write({'result': 'pass'})
        order.action_qc_pass()
        self.assertTrue(order.dye_qc_done)

    def test_16_qc_fail_returns_to_dyeing(self):
        order = self._order()
        order.action_confirm()
        with self.assertRaises(UserError):
            order.action_qc_fail()
        self._finish(order, 'preparation', 'process')
        order.qc_hex = '#0505F5'
        order.action_qc_fail()
        self.assertEqual(self._step(order, 'process').state, 'progress')
        self.assertEqual(self._step(order, 'qc').state, 'blocked')
        self.assertFalse(order.qc_hex)

    # -- Produce ------------------------------------------------------------

    def test_17_produce_needs_finished_steps_and_weight(self):
        order = self._order()
        order.action_confirm()
        order.finished_weight = 9.5
        with self.assertRaises(UserError):
            order.button_mark_done()
        self._to_produce(order, 0.0)
        with self.assertRaises(UserError):
            order.button_mark_done()

    def test_18_produce_moves_the_stock(self):
        order = self._order()
        order.action_confirm()
        self._to_produce(order, 9.5)
        order.button_mark_done()
        self.assertEqual(order.state, 'done')
        self.assertAlmostEqual(order.process_loss_percent, 5.0)
        self.assertAlmostEqual(self._on_hand(self.fabric), 90.0)
        self.assertAlmostEqual(self._on_hand(order.product_id), 9.5)
        self.assertAlmostEqual(self._on_hand(self.dye), 9.8)
        self.assertAlmostEqual(self._on_hand(self.salt), 96.0)
        self.assertFalse(self.env['mrp.production'].search([
            ('dye_recipe_id', '=', self.recipe.id), ('id', '!=', order.id)]), "No backorder")

    def test_19_produce_is_blocked_without_dye_stock(self):
        order = self._order()
        order.action_confirm()
        self._to_produce(order, 9.5)
        self._add_stock(self.dye, -10.0)
        with self.assertRaisesRegex(UserError, 'Test Red Dye'):
            order.button_mark_done()

    def test_20_additions_become_a_new_recipe_version(self):
        order = self._order()
        order.action_confirm()
        with self.assertRaises(UserError):
            order.action_recipe_from_additions()
        move = order.move_raw_ids.filtered(lambda m: m.product_id == self.dye)
        move.product_uom_qty += 0.05
        action = order.action_recipe_from_additions()
        new = self.env['textile.lab.recipe'].browse(action['res_id'])
        self.assertEqual((new.state, new.version, new.formulation_method), ('draft', 2, 'correction'))
        self.assertAlmostEqual(new.line_ids.filtered(lambda l: l.product_id == self.dye).amount, 2.5)

    def test_21_normal_manufacturing_order_is_unaffected(self):
        order = self.env['mrp.production'].create({
            'product_id': self.other_fabric.id, 'product_qty': 1.0,
            'move_raw_ids': [Command.create({'product_id': self.dye.id, 'product_uom_qty': 0.1})],
        })
        order.action_confirm()
        self.assertFalse(order.is_dyeing_order)
        self.assertFalse(order.workorder_ids.filtered('textile_stage'))
