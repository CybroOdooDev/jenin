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

from psycopg2 import IntegrityError

from odoo.exceptions import ValidationError
from odoo.tests.common import tagged
from odoo.tools import mute_logger

from .common import TextileHrCommon


@tagged('post_install', '-at_install')
class TestTextileShift(TextileHrCommon):
    """Cover shifts, roster rules, handovers, attendance links and piece wages."""

    def test_01_net_hours(self):
        """Net hours are the shift length minus the break, also past midnight."""
        self.assertAlmostEqual(self.morning.net_hours, 7.5)
        self.assertAlmostEqual(self.night.net_hours, 7.25)

    def test_02_invalid_hours(self):
        """Times outside a day, equal times and long breaks are rejected."""
        with self.assertRaises(ValidationError):
            self.morning.hour_to = 24
        with self.assertRaises(ValidationError):
            self.morning.write({'hour_from': 8, 'hour_to': 8})
        with self.assertRaises(ValidationError):
            self.morning.break_minutes = 480

    def test_03_unique_name(self):
        """A shift name is unique per company."""
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError), self.cr.savepoint():
            self.env['textile.shift'].create({'name': 'Test Morning', 'timezone': 'UTC'})

    def test_04_utc_bounds(self):
        """Shift bounds are converted from the shift time zone to UTC."""
        self.assertEqual(self.morning._get_utc_bounds(self.monday), (self._dt(self.monday, 6), self._dt(self.monday, 14)))
        self.assertEqual(self.night._get_utc_bounds(self.monday), (self._dt(self.monday, 22), self._dt(self.tuesday, 6)))
        kolkata = self.morning.copy({'name': 'Kolkata Morning', 'timezone': 'Asia/Kolkata'})
        self.assertEqual(kolkata._get_utc_bounds(self.monday)[0], self._dt(self.monday, 0, 30))

    def test_05_daylight_saving_boundary(self):
        """A boundary in a skipped daylight-saving hour is rejected."""
        shift = self.morning.copy({'name': 'Brussels Early', 'timezone': 'Europe/Brussels', 'hour_from': 2.5, 'hour_to': 10})
        with self.assertRaises(ValidationError):
            shift._get_utc_bounds(date(2027, 3, 28))

    def test_06_roster_bounds_and_name(self):
        """A roster takes its window from the shift and shows employee, shift and date."""
        roster = self._roster(self.employee_a, self.night, self.monday, equipment_id=self.machine.id)
        self.assertEqual((roster.start_at, roster.end_at), (self._dt(self.monday, 22), self._dt(self.tuesday, 6)))
        self.assertIn('Operator A / Test Night', roster.display_name)

    def test_07_one_shift_per_date(self):
        """An employee cannot get two shifts on one date."""
        self._roster(self.employee_a, self.morning, self.monday)
        with mute_logger('odoo.sql_db'), self.assertRaises((IntegrityError, ValidationError)), self.cr.savepoint():
            self._roster(self.employee_a, self.evening, self.monday)

    def test_08_no_overlap(self):
        """Shifts of the same employee cannot overlap across dates."""
        self._roster(self.employee_a, self.night, self.monday)
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError), self.cr.savepoint():
            self._roster(self.employee_a, self.early, self.tuesday)
        self._roster(self.employee_b, self.night, self.monday)
        self._roster(self.employee_b, self.morning, self.tuesday)

    def test_09_one_shift_python_check(self):
        """The Python check reports duplicates that already exist."""
        roster = self._roster(self.employee_a, self.morning, self.monday)
        roster._check_one_shift_per_employee_date()
        self.env.cr.execute('ALTER TABLE textile_shift_roster DROP CONSTRAINT textile_shift_roster_one_shift_per_employee_date')
        with self.assertRaises(ValidationError):
            self._roster(self.employee_a, self.evening, self.monday)

    def test_10_piece_wages(self):
        """Piece wages are output times rate, and a unit is required."""
        roster = self._roster(self.employee_a, self.morning, self.monday)
        roster.write({'output_qty': 120.5, 'piece_rate': 0.85, 'output_uom_id': self.env.ref('uom.product_uom_kgm').id})
        self.assertAlmostEqual(roster.piece_wages, 102.43)
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError), self.cr.savepoint():
            self._roster(self.employee_b, self.morning, self.monday, output_qty=5, piece_rate=1)

    def test_15_report_measures(self):
        """The report sums quantity and wages and averages the piece rate."""
        kilogram = self.env.ref('uom.product_uom_kgm')
        self._roster(self.employee_a, self.morning, self.monday,
                     output_qty=100, piece_rate=1, output_uom_id=kilogram.id)
        self._roster(self.employee_b, self.morning, self.monday,
                     output_qty=50, piece_rate=2, output_uom_id=kilogram.id)
        [(quantity, rate, wages)] = self.env['textile.shift.roster']._read_group(
            [('shift_id', '=', self.morning.id)], [], ['output_qty:sum', 'piece_rate:avg', 'piece_wages:sum'],
        )
        self.assertEqual((quantity, rate, wages), (150, 1.5, 200))
        fields_info = self.env['textile.shift.roster'].fields_get(['output_qty', 'piece_rate', 'piece_wages'], ['aggregator'])
        self.assertEqual({name: info['aggregator'] for name, info in fields_info.items()},
                         {'output_qty': 'sum', 'piece_rate': 'avg', 'piece_wages': 'sum'})

    def test_11_shift_company_change(self):
        """A shift with rosters cannot move to another company."""
        self._roster(self.employee_a, self.morning, self.monday)
        other = self.env['res.company'].create({'name': 'Other Mill'})
        with self.assertRaises(ValidationError):
            self.morning.with_context(allowed_company_ids=[self.company.id, other.id]).sudo().company_id = other

    def test_12_handover(self):
        """A handover copies employee, machine and date from its roster."""
        roster = self._roster(self.employee_a, self.morning, self.monday, equipment_id=self.machine.id)
        handover = self.env['textile.shift.handover'].create({'roster_id': roster.id, 'notes': 'Feeder 12 changed.'})
        self.assertEqual(handover.employee_id, self.employee_a)
        self.assertEqual(handover.equipment_id, self.machine)
        self.assertEqual(handover.date, self.monday)
        self.assertEqual(roster.handover_ids, handover)

    def test_13_attendance_link(self):
        """A linked attendance must be the same employee and overlap the shift."""
        roster = self._roster(self.employee_a, self.morning, self.monday)
        Attendance = self.env['hr.attendance']
        attendance = Attendance.create({
            'employee_id': self.employee_a.id, 'textile_roster_id': roster.id,
            'check_in': self._dt(self.monday, 6), 'check_out': self._dt(self.monday, 14),
        })
        self.assertEqual(roster.attendance_ids, attendance)
        with self.assertRaises(ValidationError):
            Attendance.create({
                'employee_id': self.employee_b.id, 'textile_roster_id': roster.id,
                'check_in': self._dt(self.monday, 7), 'check_out': self._dt(self.monday, 8),
            })
        with self.assertRaises(ValidationError):
            attendance.write({'check_in': self._dt(self.monday, 15), 'check_out': self._dt(self.monday, 16)})
        with self.assertRaises(ValidationError):
            roster.date = self.tuesday

    def test_14_open_attendance(self):
        """The Shift Attendance button opens the roster's attendances."""
        roster = self._roster(self.employee_a, self.morning, self.monday)
        action = roster.action_open_attendance()
        self.assertEqual(action['domain'], [('textile_roster_id', '=', roster.id)])
        self.assertEqual(action['context']['default_employee_id'], self.employee_a.id)
