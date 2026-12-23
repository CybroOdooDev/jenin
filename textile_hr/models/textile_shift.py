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
from collections import defaultdict
from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import format_date
from odoo.tools.intervals import Intervals


class TextileShift(models.Model):
    """A recurring working shift with start and end times in a time zone."""

    _name = 'textile.shift'
    _description = 'Textile Shift'
    _check_company_auto = True

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
    )
    timezone = fields.Selection(
        [(zone, zone) for zone in pytz.all_timezones], required=True,
        default=lambda self: (
            self.env.company.resource_calendar_id.tz
            or self.env.company.partner_id.tz
            or self.env.user.tz
            or 'UTC'
        ),
    )
    hour_from = fields.Float(string='Start Time', required=True, default=8)
    hour_to = fields.Float(string='End Time', required=True, default=16)
    break_minutes = fields.Integer()
    net_hours = fields.Float(compute='_compute_net_hours')

    _unique_name = models.Constraint(
        'UNIQUE(company_id, name)', 'The shift name must be unique per company.',
    )

    def _duration_minutes(self):
        """Return the shift length in minutes, wrapping past midnight."""
        self.ensure_one()
        return (round(self.hour_to * 60) - round(self.hour_from * 60)) % 1440

    @api.depends('hour_from', 'hour_to', 'break_minutes')
    def _compute_net_hours(self):
        """Compute the shift length minus the break, in hours."""
        for shift in self:
            shift.net_hours = (shift._duration_minutes() - shift.break_minutes) / 60

    @api.constrains('hour_from', 'hour_to', 'break_minutes')
    def _check_hours(self):
        """Keep times within a day and the break shorter than the shift."""
        for shift in self:
            if any(not 0 <= hour < 24 or round(hour * 60) >= 1440
                   for hour in (shift.hour_from, shift.hour_to)):
                raise ValidationError(self.env._('Shift times must be between 00:00 and 23:59.'))
            if not 0 <= shift.break_minutes < shift._duration_minutes():
                raise ValidationError(self.env._(
                    'Start and end times must differ, and the break must be shorter than the shift.'
                ))

    @api.constrains('company_id')
    def _check_roster_companies(self):
        """Prevent moving a shift away from the company of its rosters."""
        rosters = self.env['textile.shift.roster'].sudo()
        for shift in self:
            if rosters.search_count([
                ('shift_id', '=', shift.id),
                ('company_id', '!=', shift.company_id.id),
            ], limit=1):
                raise ValidationError(self.env._('An assigned shift must stay in its roster company.'))

    def _get_utc_bounds(self, date):
        """Return the naive UTC start and end of this shift on the given date."""
        self.ensure_one()
        midnight = datetime.combine(date, time.min)
        start = midnight + timedelta(minutes=round(self.hour_from * 60))
        end = start + timedelta(minutes=self._duration_minutes())
        zone = pytz.timezone(self.timezone)
        try:
            return tuple(
                zone.localize(value, is_dst=None).astimezone(pytz.UTC).replace(tzinfo=None)
                for value in (start, end)
            )
        except (pytz.AmbiguousTimeError, pytz.NonExistentTimeError) as error:
            raise ValidationError(self.env._(
                'A shift boundary falls on a daylight-saving transition. Choose an unambiguous time.'
            )) from error


class TextileShiftRoster(models.Model):
    """One employee working one shift on one date, optionally on a machine."""

    _name = 'textile.shift.roster'
    _description = 'Textile Shift Roster'
    _rec_name = 'employee_id'
    _order = 'date desc, start_at, id'
    _check_company_auto = True

    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
    )
    date = fields.Date(string='Shift Date', required=True, default=fields.Date.context_today)
    shift_id = fields.Many2one('textile.shift', required=True, check_company=True, ondelete='restrict')
    employee_id = fields.Many2one('hr.employee', required=True, check_company=True, ondelete='restrict')
    department_id = fields.Many2one(related='employee_id.department_id', store=True)
    equipment_id = fields.Many2one(
        'maintenance.equipment', string='Machine', check_company=True, ondelete='restrict',
    )
    start_at = fields.Datetime(compute='_compute_bounds', store=True)
    end_at = fields.Datetime(compute='_compute_bounds', store=True)
    leave_coverage = fields.Selection(
        [('none', 'No Overlap'), ('partial', 'Partial Shift'), ('full', 'Full Shift')],
        string='Approved Leave', compute='_compute_leave_conflicts',
        help='How much of the roster window overlaps approved time off.',
    )
    attendance_ids = fields.One2many('hr.attendance', 'textile_roster_id')
    handover_ids = fields.One2many('textile.shift.handover', 'roster_id')
    currency_id = fields.Many2one(related='company_id.currency_id')
    output_qty = fields.Float(string='Production Quantity')
    output_uom_id = fields.Many2one('uom.uom', string='Output Unit')
    piece_rate = fields.Float(
        digits='Product Price', aggregator='avg', help='Company currency per output unit.',
    )
    piece_wages = fields.Monetary(compute='_compute_piece_wages', store=True)

    _one_shift_per_employee_date = models.Constraint(
        'UNIQUE(employee_id, date)',
        'This employee already has a shift assignment on this date.',
    )

    # A singleton employee range supports GiST equality without a database extension.
    _no_employee_overlap = models.Constraint(
        'EXCLUDE USING gist (int8range(employee_id, employee_id::bigint + 1) WITH &&, '
        'tsrange(start_at, end_at) WITH &&) WHERE (start_at IS NOT NULL AND end_at IS NOT NULL)',
        'This employee has an overlapping shift assignment.',
    )
    _valid_wage_inputs = models.Constraint(
        'CHECK(output_qty >= 0 AND piece_rate >= 0 '
        'AND (output_uom_id IS NOT NULL OR (output_qty = 0 AND piece_rate = 0)))',
        'Enter nonnegative quantities and rates, and specify the output unit.',
    )

    @api.constrains('employee_id', 'date')
    def _check_one_shift_per_employee_date(self):
        """Allow one shift per employee and date, also where the SQL constraint is missing."""
        counts = self.sudo()._read_group(
            [('employee_id', 'in', self.employee_id.ids), ('date', 'in', self.mapped('date'))],
            ['employee_id', 'date:day'],
            ['__count'],
        )
        duplicates = {(employee.id, fields.Date.to_date(day)) for employee, day, count in counts if count > 1}
        if any((roster.employee_id.id, roster.date) in duplicates for roster in self):
            raise ValidationError(self.env._('This employee already has a shift assignment on this date.'))

    @api.depends('employee_id.name', 'date', 'shift_id.name')
    def _compute_display_name(self):
        """Show the employee, shift and date."""
        for roster in self:
            roster.display_name = ' / '.join(filter(None, [
                roster.employee_id.name,
                roster.shift_id.name,
                format_date(self.env, roster.date) if roster.date else False,
            ]))

    @api.depends('date', 'shift_id')
    def _compute_bounds(self):
        """Compute the roster window from the shift times on the shift date."""
        for roster in self:
            start, end = False, False
            if roster.date and roster.shift_id:
                start, end = roster.shift_id._get_utc_bounds(roster.date)
            roster.start_at = start
            roster.end_at = end

    @api.model
    def _clip_intervals(self, intervals, start, end):
        """Return the parts of the intervals that fall inside start and end."""
        return [(max(left, start), min(right, end)) for left, right in intervals if left < end and right > start]

    @api.model
    def _get_approved_leaves(self, company, start, end, employees=None):
        """Return approved time off overlapping the window."""
        leaves = self.env['hr.leave'].sudo()
        if company not in self.env.companies or (employees is not None and not employees):
            return leaves
        # Scheduling needs the approved windows, including leave the scheduler cannot open.
        return leaves.search([
            ('employee_id', '!=', False),
            *([('employee_id', 'in', employees.ids)] if employees is not None else []),
            ('company_id', '=', company.id),
            ('state', '=', 'validate'),
            ('date_from', '<', end),
            ('date_to', '>', start),
        ])

    @api.model
    def _get_approved_leave_intervals(self, company, employees, start, end):
        """Return merged approved leave intervals per employee id."""
        intervals = defaultdict(list)
        for leave in self._get_approved_leaves(company, start, end, employees):
            intervals[leave.employee_id.id].append((leave.date_from, leave.date_to, frozenset()))
        return {
            employee_id: [(left, right) for left, right, _leaves in Intervals(windows)]
            for employee_id, windows in intervals.items()
        }

    @api.depends('company_id', 'employee_id', 'start_at', 'end_at')
    @api.depends_context('company')
    def _compute_leave_conflicts(self):
        """Flag how much of the roster window approved leave covers."""
        self.leave_coverage = 'none'
        scheduled = self.filtered(lambda roster: roster.employee_id and roster.start_at and roster.end_at)
        for company, rosters in scheduled.grouped('company_id').items():
            start = min(rosters.mapped('start_at'))
            end = max(rosters.mapped('end_at'))
            leave_intervals = self._get_approved_leave_intervals(company, rosters.employee_id, start, end)
            affected = rosters.filtered(lambda roster: roster.employee_id.id in leave_intervals)
            for roster in affected:
                leave = self._clip_intervals(leave_intervals[roster.employee_id.id], roster.start_at, roster.end_at)
                if not leave:
                    continue
                roster.leave_coverage = 'full' if leave == [(roster.start_at, roster.end_at)] else 'partial'

    @api.depends('output_qty', 'piece_rate', 'currency_id')
    def _compute_piece_wages(self):
        """Compute output times rate, rounded to the company currency."""
        for roster in self:
            amount = roster.output_qty * roster.piece_rate
            roster.piece_wages = roster.currency_id.round(amount) if roster.currency_id else amount

    @api.constrains('date', 'shift_id', 'employee_id')
    def _check_employee_schedule(self):
        """Recheck linked attendances when the roster window changes."""
        self.sudo().attendance_ids._check_textile_roster()

    def action_open_attendance(self):
        """Open the attendances linked to this roster entry."""
        self.ensure_one()
        self.check_access('read')
        action = self.env['ir.actions.actions']._for_xml_id('textile_hr.textile_attendance_action')
        action.update(
            name=self.env._('Shift Attendance'),
            domain=[('textile_roster_id', '=', self.id)],
            context={
                'default_textile_roster_id': self.id,
                'default_employee_id': self.employee_id.id,
            },
        )
        return action


class TextileShiftHandover(models.Model):
    """Notes passed from one shift to the next for a roster entry."""

    _name = 'textile.shift.handover'
    _description = 'Textile Shift Handover'
    _rec_name = 'roster_id'
    _order = 'create_date desc, id desc'

    roster_id = fields.Many2one('textile.shift.roster', required=True, ondelete='restrict')
    company_id = fields.Many2one(related='roster_id.company_id', store=True)
    employee_id = fields.Many2one(related='roster_id.employee_id', store=True)
    equipment_id = fields.Many2one(related='roster_id.equipment_id', store=True)
    date = fields.Date(related='roster_id.date', store=True)
    notes = fields.Text(required=True)

    @api.constrains('roster_id')
    def _check_roster_access(self):
        """Require read access to the roster the handover is attached to."""
        self.roster_id.check_access('read')
