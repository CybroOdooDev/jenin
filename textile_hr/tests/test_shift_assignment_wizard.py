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
from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests.common import tagged

from .common import TextileHrCommon


@tagged('post_install', '-at_install')
class TestShiftAssignmentWizard(TextileHrCommon):
    """Cover the Assign Shifts wizard."""

    def _wizard(self, shift=None, **values):
        """Create a wizard for the given shift."""
        return self.env['textile.shift.assignment.wizard'].create({
            'shift_id': (shift or self.morning).id, 'date': self.monday, **values,
        })

    def _rosters(self, employees=None):
        """Return the roster entries of the given employees."""
        employees = employees or (self.employee_a | self.employee_b | self.employee_user)
        return self.env['textile.shift.roster'].search([('employee_id', 'in', employees.ids)])

    def test_01_date_range_weekdays(self):
        """A date range creates one entry per employee and weekday."""
        action = self._wizard(
            date_to=date(2027, 3, 7), weekdays_only=True,
            employee_ids=[Command.set((self.employee_a | self.employee_b).ids)],
        ).action_assign()
        rosters = self._rosters()
        self.assertEqual(len(rosters), 10)
        self.assertTrue(all(roster.date.weekday() < 5 for roster in rosters))
        self.assertEqual(set(action['domain'][0][2]), set(rosters.ids))

    def test_02_all_employees(self):
        """All active employees of the company are assigned."""
        self._wizard(all_employees=True).action_assign()
        employees = self.env['hr.employee'].search([('company_id', '=', self.company.id)])
        rosters = self.env['textile.shift.roster'].search([('date', '=', self.monday)])
        self.assertEqual(rosters.employee_id, employees)

    def test_03_existing_entries_reused(self):
        """Running the wizard twice does not duplicate entries."""
        wizard = self._wizard(employee_ids=[Command.set(self.employee_a.ids)])
        wizard.action_assign()
        wizard.action_assign()
        self.assertEqual(len(self._rosters()), 1)

    def test_04_invalid_input(self):
        """Wrong dates, inactive shifts and ineligible employees are rejected."""
        with self.assertRaises(UserError):
            self._wizard(date_to=date(2027, 2, 1), employee_ids=[Command.set(self.employee_a.ids)]).action_assign()
        with self.assertRaises(UserError):
            self._wizard(
                date=date(2027, 3, 6), date_to=date(2027, 3, 7), weekdays_only=True,
                employee_ids=[Command.set(self.employee_a.ids)],
            ).action_assign()
        other = self.env['res.company'].create({'name': 'Other Mill'})
        outsider = self.env['hr.employee'].create({'name': 'Outsider', 'company_id': other.id})
        with self.assertRaises(UserError):
            self._wizard(employee_ids=[Command.set(outsider.ids)]).action_assign()
        wizard = self._wizard(employee_ids=[Command.set(self.employee_a.ids)])
        self.morning.active = False
        with self.assertRaises(UserError):
            wizard.action_assign()

    def test_05_no_employees(self):
        """A company without employees cannot be assigned."""
        other = self.env['res.company'].create({'name': 'Empty Mill'})
        shift = self.env['textile.shift'].create({'name': 'Empty Shift', 'timezone': 'UTC', 'company_id': other.id})
        wizard = self.env['textile.shift.assignment.wizard'].with_context(
            allowed_company_ids=[self.company.id, other.id],
        ).create({'shift_id': shift.id, 'date': self.monday, 'all_employees': True})
        with self.assertRaises(UserError):
            wizard.action_assign()

    def test_06_skip_approved_leave(self):
        """Days fully covered by approved leave are skipped with a warning."""
        leave = self._approved_leave(self.employee_a, self.monday)
        start, end = leave.date_from, leave.date_to
        inside = self.morning.copy({
            'name': 'Inside Leave', 'break_minutes': 0,
            'hour_from': start.hour + start.minute / 60 + 1, 'hour_to': end.hour + end.minute / 60 - 1,
        })
        result = self.env['textile.shift.assignment.wizard'].create({
            'shift_id': inside.id, 'date': self.monday,
            'employee_ids': [Command.set((self.employee_a | self.employee_b).ids)],
        }).action_assign()
        self.assertEqual(result['tag'], 'display_notification')
        self.assertIn('approved leave', result['params']['message'])
        self.assertEqual(self._rosters().employee_id, self.employee_b)
        with self.assertRaises(UserError):
            self.env['textile.shift.assignment.wizard'].create({
                'shift_id': inside.id, 'date': self.monday, 'employee_ids': [Command.set(self.employee_a.ids)],
            }).action_assign()

    def test_07_skip_existing_shift(self):
        """Employees who already have another shift that day are skipped, not failed."""
        self._roster(self.employee_a, self.evening, self.monday)
        result = self._wizard(employee_ids=[Command.set((self.employee_a | self.employee_b).ids)]).action_assign()
        self.assertEqual(result['tag'], 'display_notification')
        self.assertIn('already has a shift', result['params']['message'])
        self.assertEqual(self._rosters(self.employee_b).shift_id, self.morning)
        self.assertEqual(self._rosters(self.employee_a).shift_id, self.evening)
        with self.assertRaises(UserError):
            self._wizard(employee_ids=[Command.set(self.employee_a.ids)]).action_assign()

    def test_08_skip_overlapping_shift(self):
        """Employees whose previous night shift overlaps are skipped."""
        self._roster(self.employee_a, self.night, self.monday)
        result = self._wizard(
            shift=self.early, date=self.tuesday,
            employee_ids=[Command.set((self.employee_a | self.employee_b).ids)],
        ).action_assign()
        self.assertEqual(result['tag'], 'display_notification')
        self.assertEqual(self._rosters(self.employee_a).shift_id, self.night)
        self.assertEqual(self._rosters(self.employee_b).shift_id, self.early)
