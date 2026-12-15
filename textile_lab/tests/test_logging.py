# -*- coding: utf-8 -*-
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import TextileLabCommon

LOGGERS = 'odoo.addons.textile_lab.models'


@tagged('post_install', '-at_install')
class TestLogging(TextileLabCommon):

    def test_01_refused_actions_are_logged(self):
        dip = self.env['textile.lab.dip'].create({})
        with self.assertLogs(LOGGERS, 'WARNING') as logs, self.assertRaises(UserError):
            dip.action_start()
        self.assertIn('Select the shade', logs.output[0])
        self.assertIn(f'textile.lab.dip({dip.id},)', logs.output[0])

    def test_02_state_changes_are_logged(self):
        dip = self.env['textile.lab.dip'].create({'shade_id': self._shade().id})
        with self.assertLogs(LOGGERS, 'INFO') as logs:
            dip.action_start()
        self.assertIn(f'Lab dip {dip.name}: draft -> in_progress', logs.output[0])

    def test_03_recipe_approval_is_logged(self):
        recipe = self._recipe(self._shade(), approve=False)
        with self.assertLogs(LOGGERS, 'INFO') as logs:
            recipe.action_approve()
        self.assertIn('draft -> approved', logs.output[0])
