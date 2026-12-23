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
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HrAttendance(models.Model):
    """Link attendances to the textile shift roster entry they belong to."""

    _inherit = 'hr.attendance'

    textile_roster_id = fields.Many2one(
        'textile.shift.roster', string='Textile Shift Assignment', ondelete='restrict',
        groups='hr.group_hr_user', copy=False,
    )

    @api.constrains('textile_roster_id', 'employee_id', 'check_in', 'check_out')
    def _check_textile_roster(self):
        """Require the same employee and an overlap with the assigned shift."""
        for attendance in self.sudo():
            roster = attendance.textile_roster_id
            if not roster:
                continue
            if roster.employee_id != attendance.employee_id:
                raise ValidationError(self.env._('The attendance employee must match the shift assignment.'))
            if (attendance.check_in >= roster.end_at
                    or (attendance.check_out and attendance.check_out <= roster.start_at)):
                raise ValidationError(self.env._('The attendance must overlap the assigned shift.'))
