# -*- coding: utf-8 -*-
from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import TextileLabCommon


@tagged('post_install', '-at_install')
class TestRecipe(TextileLabCommon):

    def test_01_versions_are_counted_per_shade_and_fabric(self):
        shade = self._shade()
        first = self._recipe(shade, approve=False)
        second = self._recipe(shade, approve=False)
        other = self._recipe(shade, fabric=self.other_fabric, approve=False)
        self.assertEqual((first.version, second.version, other.version), (1, 2, 1))
        self.assertEqual(second.display_name, 'Test Red [#C81E1E] - Test Greige Fabric v2')

    def test_02_changing_fabric_renumbers_the_version(self):
        shade = self._shade()
        self._recipe(shade, fabric=self.other_fabric, approve=False)
        recipe = self._recipe(shade, approve=False)
        recipe.fabric_product_id = self.other_fabric
        self.assertEqual(recipe.version, 2)

    def test_03_approval_needs_a_material(self):
        recipe = self.env['textile.lab.recipe'].create({'shade_id': self._shade().id})
        with self.assertRaises(UserError):
            recipe.action_approve()

    def test_04_approval_records_who_and_replaces_the_old_one(self):
        shade = self._shade()
        old = self._recipe(shade)
        new = self._recipe(shade, approve=False)
        new.with_user(self.lab_user).action_approve()
        self.assertEqual(new.state, 'approved')
        self.assertEqual(new.approved_by, self.lab_user)
        self.assertTrue(new.approval_date)
        self.assertEqual(old.state, 'obsolete')
        self.assertEqual(shade.recipe_id, new)

    def test_05_approved_materials_are_locked(self):
        recipe = self._recipe(self._shade())
        with self.assertRaises(UserError):
            recipe.line_ids[0].amount = 3.0
        with self.assertRaises(UserError):
            recipe.line_ids[0].unlink()
        with self.assertRaises(UserError):
            self.env['textile.lab.recipe.line'].create(
                {'recipe_id': recipe.id, 'product_id': self.dye.id, 'amount': 1.0})

    def test_06_new_version_is_an_editable_copy(self):
        recipe = self._recipe(self._shade())
        new = self.env['textile.lab.recipe'].browse(recipe.action_new_version()['res_id'])
        self.assertEqual((new.state, new.version), ('draft', 2))
        self.assertEqual(new.line_ids.product_id, recipe.line_ids.product_id)
        new.line_ids[0].amount = 2.5
        self.assertEqual(recipe.line_ids[0].amount, 2.0)

    def test_07_amount_must_be_positive(self):
        recipe = self._recipe(self._shade(), approve=False)
        with self.assertRaises(IntegrityError), mute_logger('odoo.sql_db'), self.cr.savepoint():
            recipe.line_ids = [Command.create({'product_id': self.dye.id, 'amount': 0.0})]
            self.env.flush_all()

    def test_08_dye_class_comes_from_the_materials(self):
        self.dye.dye_class_id = self.env.ref('textile_lab.dye_class_reactive')
        self.assertEqual(self._recipe(self._shade()).dye_class, 'Reactive')

    def test_09_unsaved_recipe_is_called_new_recipe(self):
        self.assertEqual(self.env['textile.lab.recipe'].new({}).display_name, 'New Recipe')
