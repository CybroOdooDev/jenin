from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class HrAttendance(models.Model):
    _inherit = "hr.attendance"

    textile_roster_id = fields.Many2one(
        "textile.shift.roster", string="Textile Shift Assignment", ondelete="restrict",
        groups="hr.group_hr_user", copy=False,
    )

    @api.constrains("textile_roster_id", "employee_id", "check_in", "check_out")
    def _check_textile_roster(self):
        for attendance in self.sudo():
            roster = attendance.textile_roster_id
            if not roster:
                continue
            if roster.employee_id != attendance.employee_id:
                raise ValidationError(_("The attendance employee must match the shift assignment."))
            if (attendance.check_in >= roster.end_at
                    or (attendance.check_out and attendance.check_out <= roster.start_at)):
                raise ValidationError(_("The attendance must overlap the assigned shift."))
