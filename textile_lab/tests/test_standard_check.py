# -*- coding: utf-8 -*-
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import TextileLabCommon


@tagged('post_install', '-at_install')
class TestStandardCheck(TextileLabCommon):
    """The pop-up that lists standards to compare with the buyer's sample."""

    def _check(self):
        dip = self.env['textile.lab.dip'].create({
            'flow_type': 'buyer', 'partner_id': self.buyer.id,
            'fabric_product_id': self.fabric.id, 'target_hex': '#1F3A93'})
        action = dip.action_start()
        return dip, self.env['textile.standard.check'].browse(action['res_id'])

    def test_01_lines_are_sorted_by_colour_difference(self):
        far = self._recipe(self._shade(name='Red', hex_code='#F50505'))
        near = self._recipe(self._shade(name='Navy', hex_code='#1F3A93'))
        self._recipe(self._shade(name='Draft', hex_code='#1F3A93'), approve=False)
        _dip, check = self._check()
        self.assertEqual(check.line_ids.recipe_id, near | far)
        self.assertEqual(check.line_ids[0].recipe_id, near)
        self.assertEqual(check.selected_line_id.recipe_id, near)
        self.assertTrue(check.line_ids[0].is_close)
        self.assertFalse(check.line_ids[1].is_close)

    def test_02_nothing_is_preselected_without_a_close_colour(self):
        self._recipe(self._shade(name='Red', hex_code='#F50505'))
        _dip, check = self._check()
        self.assertFalse(check.selected_line_id)
        with self.assertRaises(UserError):
            check.action_matched()

    def test_03_compare_shows_a_distant_colour_as_above_limit(self):
        self._recipe(self._shade(name='Red', hex_code='#F50505'))
        _dip, check = self._check()
        check.line_ids[0].action_compare()
        self.assertTrue(check.above_threshold)

    def test_04_matched_from_the_popup(self):
        recipe = self._recipe(self._shade(name='Navy', hex_code='#1F3A93'))
        dip, check = self._check()
        check.action_matched()
        self.assertEqual(dip.standard_recipe_id, recipe)
        self.assertEqual(dip.state, 'in_progress')

    def test_05_not_matched_from_the_popup(self):
        dip, check = self._check()
        check.action_not_matched()
        self.assertEqual(dip.standard_result, 'not_matched')
        self.assertTrue(dip.shade_id)
