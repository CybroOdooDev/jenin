# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from odoo.tests.common import tagged

from .common import TextileHrCommon


@tagged('post_install', '-at_install')
class TestTextileRosterLeave(TextileHrCommon):
    """Cover approved leave conflicts on roster entries."""

    def test_01_leave_conflicts(self):
        """Approved leave is flagged as covering the full shift, part of it, or none."""
        leave = self._approved_leave(self.employee_a, self.monday)
        self.assertEqual(leave.state, 'validate')
        start, end = leave.date_from, leave.date_to
        inside = self.morning.copy({
            'name': 'Inside Leave',
            'hour_from': start.hour + start.minute / 60 + 1,
            'hour_to': end.hour + end.minute / 60 - 1,
            'break_minutes': 0,
        })
        full = self._roster(self.employee_a, inside, self.monday)
        self.assertEqual(full.leave_coverage, 'full')

        self._approved_leave(self.employee_b, self.monday)
        spanning = self.morning.copy({
            'name': 'Spanning Leave',
            'hour_from': (start.hour + 23) % 24,
            'hour_to': (start.hour + 2) % 24,
            'break_minutes': 0,
        })
        partial = self._roster(self.employee_b, spanning, self.monday)
        self.assertEqual(partial.leave_coverage, 'partial')

        clear = self._roster(self.employee_user, self.morning, self.monday)
        self.assertEqual(clear.leave_coverage, 'none')
