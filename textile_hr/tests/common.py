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
from datetime import date, datetime

from odoo.tests.common import TransactionCase, new_test_user


class TextileHrCommon(TransactionCase):
    """Shared shifts, employees and a machine for textile_hr tests."""

    @classmethod
    def setUpClass(cls):
        """Create UTC shifts, employees and a machine."""
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.partner_id.tz = 'UTC'
        if cls.company.resource_calendar_id:
            cls.company.resource_calendar_id.tz = 'UTC'
        Shift = cls.env['textile.shift']
        cls.morning = Shift.create({
            'name': 'Test Morning', 'timezone': 'UTC', 'hour_from': 6, 'hour_to': 14, 'break_minutes': 30,
        })
        cls.evening = Shift.create({
            'name': 'Test Evening', 'timezone': 'UTC', 'hour_from': 14, 'hour_to': 22, 'break_minutes': 30,
        })
        cls.night = Shift.create({
            'name': 'Test Night', 'timezone': 'UTC', 'hour_from': 22, 'hour_to': 6, 'break_minutes': 45,
        })
        cls.early = Shift.create({
            'name': 'Test Early', 'timezone': 'UTC', 'hour_from': 5, 'hour_to': 13,
        })
        cls.user_operator = new_test_user(cls.env, login='textile_hr_operator', groups='base.group_user')
        Employee = cls.env['hr.employee']
        cls.employee_a = Employee.create({'name': 'Operator A', 'company_id': cls.company.id})
        cls.employee_b = Employee.create({'name': 'Operator B', 'company_id': cls.company.id})
        cls.employee_user = Employee.create({
            'name': 'Operator With User', 'company_id': cls.company.id, 'user_id': cls.user_operator.id,
        })
        cls.machine = cls.env['maintenance.equipment'].create({'name': 'Test Loom 01', 'company_id': cls.company.id})
        cls.monday = date(2027, 3, 1)
        cls.tuesday = date(2027, 3, 2)


    @classmethod
    def _roster(cls, employee, shift, day, **values):
        """Create a roster entry."""
        return cls.env['textile.shift.roster'].create({
            'employee_id': employee.id, 'shift_id': shift.id, 'date': day, **values,
        })

    @classmethod
    def _approved_leave(cls, employee, day):
        """Create and approve a one-day leave."""
        leave_type = cls.env['hr.leave.type'].create({
            'name': 'Test Leave %s' % employee.name,
            'requires_allocation': False,
            'request_unit': 'day',
            'leave_validation_type': 'hr',
        })
        leave = cls.env['hr.leave'].with_context(tracking_disable=True).create({
            'employee_id': employee.id,
            'holiday_status_id': leave_type.id,
            'request_date_from': day,
            'request_date_to': day,
        })
        leave.action_approve()
        return leave

    @staticmethod
    def _dt(day, hour, minute=0):
        """Return a naive UTC datetime on the given day."""
        return datetime(day.year, day.month, day.day, hour, minute)
