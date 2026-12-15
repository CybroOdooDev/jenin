# -*- coding: utf-8 -*-
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import TextileLabCommon


@tagged('post_install', '-at_install')
class TestAccess(TextileLabCommon):

    def test_01_employee_reads_but_does_not_change(self):
        recipe = self._recipe(self._shade())
        self.assertEqual(recipe.with_user(self.employee).state, 'approved')
        with self.assertRaises(AccessError):
            self.env['textile.shade'].with_user(self.employee).create({'name': 'No'})
        with self.assertRaises(UserError):
            recipe.with_user(self.employee).action_approve()

    def test_02_lab_user_creates_but_does_not_delete(self):
        shade = self.env['textile.shade'].with_user(self.lab_user).create({'name': 'By User'})
        dip = self.env['textile.lab.dip'].with_user(self.lab_user).create({'shade_id': shade.id})
        with self.assertRaises(AccessError):
            dip.unlink()
        with self.assertRaises(AccessError):
            shade.with_user(self.lab_user).unlink()

    def test_03_only_a_manager_changes_the_configuration(self):
        with self.assertRaises(AccessError):
            self.env['textile.lab.substrate'].with_user(self.lab_user).create({'name': 'Linen'})
        self.env['textile.lab.substrate'].with_user(self.lab_manager).create({'name': 'Linen'})

    def test_04_manager_deletes(self):
        dip = self.env['textile.lab.dip'].create({})
        dip.with_user(self.lab_manager).unlink()
        self.assertFalse(dip.exists())
