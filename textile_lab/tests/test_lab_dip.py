# -*- coding: utf-8 -*-
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import TextileLabCommon


@tagged('post_install', '-at_install')
class TestLabDip(TextileLabCommon):

    def _own_dip(self, **values):
        return self.env['textile.lab.dip'].create(dict({'flow_type': 'own'}, **values))

    def _buyer_dip(self, **values):
        return self.env['textile.lab.dip'].create(dict({
            'flow_type': 'buyer', 'partner_id': self.buyer.id, 'fabric_product_id': self.fabric.id,
            'target_hex': '#1F3A93', 'buyer_reference': 'Navy 01',
        }, **values))

    def _passed_dip_with_recipe(self, dip_method, **values):
        shade = self._shade()
        recipe = self._recipe(shade, approve=False)
        dip = dip_method(shade_id=shade.id, **values)
        dip.attempt_ids = [Command.create({'recipe_id': recipe.id, 'result': 'pass'})]
        dip.state = 'submitted'
        return dip, recipe

    # -- Own production -----------------------------------------------------

    def test_01_reference_is_numbered(self):
        first, second = self._own_dip(), self._own_dip()
        self.assertNotEqual(first.name, 'New')
        self.assertNotEqual(first.name, second.name)

    def test_02_own_flow_needs_a_shade(self):
        dip = self._own_dip()
        with self.assertRaises(UserError):
            dip.action_start()
        dip.shade_id = self._shade()
        dip.action_start()
        self.assertEqual(dip.state, 'in_progress')

    def test_03_submit_needs_an_attempt(self):
        dip = self._own_dip(shade_id=self._shade().id)
        dip.action_start()
        with self.assertRaises(UserError):
            dip.action_submit()
        dip.attempt_ids = [Command.create({})]
        dip.action_submit()
        self.assertEqual(dip.state, 'submitted')

    def test_04_only_a_manager_approves(self):
        dip, recipe = self._passed_dip_with_recipe(self._own_dip)
        with self.assertRaises(UserError):
            dip.with_user(self.lab_user).action_approve()
        dip.with_user(self.lab_manager).action_approve()
        self.assertEqual(dip.state, 'approved')
        self.assertEqual(dip.approved_attempt_id.recipe_id, recipe)
        self.assertEqual(recipe.state, 'approved')

    def test_05_approval_needs_a_passed_attempt(self):
        dip = self._own_dip(shade_id=self._shade().id, attempt_ids=[Command.create({'result': 'fail'})])
        with self.assertRaises(UserError):
            dip.action_approve()

    def test_06_open_fastness_tests_block_approval(self):
        dip, _recipe = self._passed_dip_with_recipe(self._own_dip)
        dip.action_add_standard_tests()
        dip.action_add_standard_tests()
        self.assertEqual(len(dip.fastness_ids), 8, "Standard tests are added only once")
        with self.assertRaises(UserError):
            dip.action_approve()
        for test in dip.fastness_ids:
            if test.test.startswith('meta_'):
                test.result = 'pass'
            else:
                test.achieved_grade = 4.5
        dip.action_approve()
        self.assertEqual(dip.state, 'approved')

    def test_07_fastness_grade_sets_the_result(self):
        test = self.env['textile.lab.fastness'].create(
            {'dip_id': self._own_dip().id, 'test': 'wash', 'required_grade': 4.0})
        self.assertEqual(test.result, 'pending')
        test.achieved_grade = 3.0
        self.assertEqual(test.result, 'fail')
        test.achieved_grade = 4.0
        self.assertEqual(test.result, 'pass')

    def test_08_attempts_are_numbered_and_measured(self):
        shade = self._shade(hex_code='#C81E1E')
        dip = self._own_dip(shade_id=shade.id, attempt_ids=[
            Command.create({'measured_hex': '#C81E1E'}),
            Command.create({'measured_hex': '#0505F5'}),
        ])
        first, second = dip.attempt_ids.sorted('number')
        self.assertEqual((first.number, second.number), (1, 2))
        self.assertTrue(first.within_tolerance)
        self.assertFalse(second.within_tolerance)
        first._onchange_measured_hex()
        second._onchange_measured_hex()
        self.assertEqual((first.result, second.result), ('pass', 'fail'))

    def test_09_tolerance_follows_the_system_parameter(self):
        dip = self._own_dip(shade_id=self._shade(hex_code='#F50505').id,
                            attempt_ids=[Command.create({'measured_hex': '#E01414'})])
        self.assertFalse(dip.attempt_ids.within_tolerance)
        self.env['ir.config_parameter'].sudo().set_float('textile_lab.delta_e_threshold', 10.0)
        dip.attempt_ids.invalidate_recordset(['delta_e', 'within_tolerance'])
        self.assertTrue(dip.attempt_ids.within_tolerance)

    # -- Buyer sample -------------------------------------------------------

    def test_10_buyer_sample_needs_a_buyer(self):
        with self.assertRaises(UserError):
            self.env['textile.lab.dip'].create({'flow_type': 'buyer'})

    def test_11_standard_check_needs_fabric_and_valid_colour(self):
        with self.assertRaises(UserError):
            self._buyer_dip(fabric_product_id=False).action_start()
        with self.assertRaises(UserError):
            self._buyer_dip(target_hex='blue').action_start()

    def test_12_closest_standard_is_preselected(self):
        recipe = self._recipe(self._shade(name='Navy', hex_code='#1F3A93'))
        self._recipe(self._shade(name='Red', hex_code='#F50505'))
        dip = self._buyer_dip()
        dip.action_start()
        self.assertEqual(dip.state, 'standard_check')
        self.assertEqual(dip.standard_recipe_id, recipe)
        self.assertEqual(dip.fabric_match, 'same')
        self.assertFalse(dip.above_threshold)

    def test_13_matched_reuses_the_recipe(self):
        recipe = self._recipe(self._shade(name='Navy', hex_code='#1F3A93'))
        dip = self._buyer_dip()
        dip.action_start()
        dip.action_standard_matched()
        self.assertEqual((dip.state, dip.standard_result), ('in_progress', 'matched'))
        self.assertEqual(dip.shade_id, recipe.shade_id)
        self.assertEqual(dip.attempt_ids.recipe_id, recipe)
        self.assertEqual(dip.attempt_ids.result, 'pass')

    def test_14_matched_is_refused_for_another_fabric(self):
        self._recipe(self._shade(name='Navy', hex_code='#1F3A93'), fabric=self.other_fabric)
        dip = self._buyer_dip()
        dip.action_start()
        with self.assertRaises(UserError):
            dip.action_standard_matched()

    def test_15_not_matched_requests_and_waits_for_a_recipe(self):
        dip = self._buyer_dip()
        dip.action_start()
        dip.action_standard_not_matched()
        self.assertEqual(dip.state, 'standard_check')
        self.assertEqual(dip.shade_id.hex_code, '#1F3A93')
        self.assertEqual(dip.shade_id.partner_id, self.buyer)

        dip.action_create_recipe()
        recipe = dip.recipe_id
        self.assertEqual(dip.state, 'recipe_creation')
        self.assertEqual((recipe.state, recipe.shade_id), ('draft', dip.shade_id))
        with self.assertRaises(UserError):
            dip.action_start_dyeing()

        recipe.line_ids = [Command.create({'product_id': self.dye.id, 'amount': 1.5})]
        recipe.action_approve()
        self.assertEqual(dip.state, 'recipe_approved')
        self.assertTrue(dip.activity_ids)

        dip.action_start_dyeing()
        self.assertEqual(dip.state, 'in_progress')
        self.assertEqual(dip.attempt_ids.recipe_id, recipe)

    def test_16_recipe_needs_a_not_matched_result_first(self):
        dip = self._buyer_dip()
        dip.action_start()
        with self.assertRaises(UserError):
            dip.action_create_recipe()

    def test_17_send_approve_and_reject_by_buyer(self):
        dip, recipe = self._passed_dip_with_recipe(self._buyer_dip)
        with self.assertRaises(UserError):
            dip.with_user(self.lab_user).action_send_to_buyer()
        dip.action_send_to_buyer()
        self.assertEqual(dip.state, 'sent')

        dip.action_buyer_reject()
        self.assertEqual(dip.state, 'in_progress')
        self.assertFalse(dip.approved_attempt_id)

        dip.action_send_to_buyer()
        dip.action_buyer_approve()
        self.assertEqual(dip.state, 'approved')
        self.assertEqual(recipe.buyer_id, self.buyer)
        self.assertTrue(recipe.buyer_approved_on)

    def test_18_cancel_and_reset(self):
        dip = self._buyer_dip()
        dip.action_start()
        dip.action_standard_not_matched()
        dip.action_create_recipe()
        dip.action_cancel()
        self.assertEqual(dip.state, 'cancelled')
        dip.action_reset()
        self.assertEqual(dip.state, 'draft')
        self.assertFalse(dip.recipe_id)
        self.assertFalse(dip.standard_result)
