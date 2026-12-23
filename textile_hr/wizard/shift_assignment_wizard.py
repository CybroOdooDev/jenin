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
from datetime import timedelta

from odoo import fields, models
from odoo.exceptions import UserError


class TextileShiftAssignmentWizard(models.TransientModel):
    """Assign a shift to several employees over a date range."""

    _name = 'textile.shift.assignment.wizard'
    _description = 'Assign a Textile Shift'

    shift_id = fields.Many2one('textile.shift', required=True, domain=[('active', '=', True)])
    company_id = fields.Many2one(related='shift_id.company_id')
    date = fields.Date(string='Shift Date', required=True, default=fields.Date.context_today)
    date_to = fields.Date(string='Through Date', help='Leave blank to assign only the shift date.')
    weekdays_only = fields.Boolean(string='Monday to Friday', help='Skip Saturdays and Sundays in this date range.')
    all_employees = fields.Boolean(string='All Active Employees in This Company')
    employee_ids = fields.Many2many(
        'hr.employee', string='Employees', domain="[('company_id', '=', company_id)]",
    )

    def _get_dates(self):
        """Return the dates to assign, after the weekday filter."""
        end = self.date_to or self.date
        if end < self.date:
            raise UserError(self.env._('Choose a through date on or after the shift date.'))
        dates = [self.date + timedelta(days=offset) for offset in range((end - self.date).days + 1)]
        if self.date_to and self.weekdays_only:
            dates = [day for day in dates if day.weekday() < 5]
        if not dates:
            raise UserError(self.env._('The selected range has no weekdays. Choose another range or include weekends.'))
        return dates

    def _get_employees(self):
        """Return the employees to assign, checked against the shift company."""
        employee_domain = [('company_id', '=', self.company_id.id), ('active', '=', True)]
        select_employees = not self.all_employees
        if select_employees:
            employee_domain.append(('id', 'in', self.employee_ids.ids))
        employees = self.env['hr.employee'].search(employee_domain)
        if select_employees and set(employees.ids) != set(self.employee_ids.ids):
            raise UserError(self.env._('Choose eligible employees from the shift company.'))
        if not employees:
            raise UserError(self.env._('There are no employees to assign.'))
        return employees

    def _get_busy_pairs(self, pending, bounds):
        """Return pending (date, employee) pairs that clash with an existing roster entry.

        An employee can have one shift per date, and shifts of the same employee
        cannot overlap, so either kind of clash is skipped instead of failing the batch.
        """
        if not pending:
            return set()
        employee_ids = list({employee_id for _day, employee_id in pending})
        days = list({day for day, _employee_id in pending})
        window_start = min(bounds[day][0] for day in days)
        window_end = max(bounds[day][1] for day in days)
        existing = self.env['textile.shift.roster'].sudo().search([
            ('employee_id', 'in', employee_ids),
            '|', ('date', 'in', days),
            '&', ('start_at', '<', window_end), ('end_at', '>', window_start),
        ])
        busy = set()
        for day, employee_id in pending:
            start, end = bounds[day]
            for roster in existing:
                if roster.employee_id.id != employee_id:
                    continue
                if roster.date == day or (roster.start_at and roster.start_at < end and roster.end_at > start):
                    busy.add((day, employee_id))
                    break
        return busy

    def action_assign(self):
        """Create the roster entries and open them."""
        self.ensure_one()
        self.check_access('read')
        self.shift_id.check_access('read')
        if not self.shift_id.active:
            raise UserError(self.env._('Choose an active shift.'))
        dates = self._get_dates()
        employees = self._get_employees()

        roster = self.env['textile.shift.roster']
        bounds = {day: self.shift_id._get_utc_bounds(day) for day in dates}
        pairs = {(day, employee.id) for day in dates for employee in employees}

        assignments = roster.search([
            ('company_id', '=', self.company_id.id),
            ('date', 'in', dates),
            ('employee_id', 'in', employees.ids),
            ('shift_id', '=', self.shift_id.id),
        ])
        assignments = assignments.filtered(lambda assignment: (assignment.date, assignment.employee_id.id) in pairs)
        assigned = {(assignment.date, assignment.employee_id.id) for assignment in assignments}
        pending = pairs - assigned

        on_leave = set()
        if pending:
            leave_intervals = roster._get_approved_leave_intervals(
                self.company_id, employees, bounds[dates[0]][0], bounds[dates[-1]][1],
            )
            on_leave = {
                (day, employee_id)
                for day, employee_id in pending
                if roster._clip_intervals(leave_intervals.get(employee_id, ()), *bounds[day]) == [bounds[day]]
            }
            pending -= on_leave
        busy = self._get_busy_pairs(pending, bounds)
        pending -= busy
        if not pending and not assignments:
            if on_leave and not busy:
                raise UserError(self.env._('Approved leave covers every selected shift. No assignments were created.'))
            if busy:
                raise UserError(self.env._(
                    'Every selected employee already has a shift on these dates or an overlapping shift. '
                    'No assignments were created.'
                ))

        new_assignments = [
            {
                'shift_id': self.shift_id.id,
                'company_id': self.company_id.id,
                'date': day,
                'employee_id': employee_id,
            }
            for day, employee_id in sorted(pending)
        ]
        if new_assignments:
            assignments |= roster.create(new_assignments)
        action = self.env['ir.actions.actions']._for_xml_id('textile_hr.textile_roster_action')
        action['domain'] = [('id', 'in', assignments.ids)]
        messages = []
        if on_leave:
            messages.append(self.env._(
                'Skipped %(count)s shift assignment(s) fully covered by approved leave.', count=len(on_leave),
            ))
        if busy:
            messages.append(self.env._(
                'Skipped %(count)s shift assignment(s) where the employee already has a shift on that date '
                'or an overlapping shift.', count=len(busy),
            ))
        if messages:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': ' '.join(messages),
                    'type': 'warning',
                    'next': action,
                },
            }
        return action
