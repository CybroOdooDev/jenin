# -*- coding: utf-8 -*-
from odoo.tests import tagged

from .common import TextileLabCommon


@tagged('post_install', '-at_install')
class TestLabDashboard(TextileLabCommon):

    def _data(self, user, period='all'):
        return self.env['textile.lab.dashboard'].with_user(user).get_dashboard_data(period)

    def test_01_counts_follow_new_records(self):
        before = self._data(self.lab_user)
        self.env['textile.lab.dip'].create({'date_due': '2000-01-01'})
        after = self._data(self.lab_user)
        self.assertEqual(after['dips']['open'], before['dips']['open'] + 1)
        self.assertEqual(after['dips']['new'], before['dips']['new'] + 1)
        self.assertEqual(after['dips']['overdue'], before['dips']['overdue'] + 1)

    def test_02_drill_down_matches_count(self):
        data = self._data(self.lab_user)
        Dip = self.env['textile.lab.dip']
        self.assertEqual(Dip.search_count(data['dip_domains']['open']), data['dips']['open'])

    def test_03_user_without_manufacturing_access(self):
        data = self._data(self.employee)
        self.assertFalse(data['orders'])

    def test_04_every_period_loads(self):
        for period in ('today', 'week', 'month', 'all'):
            self.assertTrue(self._data(self.env.ref('base.user_admin'), period)['orders'])
