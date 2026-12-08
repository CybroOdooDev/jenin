from datetime import timedelta

from odoo import _, fields, models
from odoo.exceptions import UserError


class TextileShiftAssignmentWizard(models.TransientModel):
    _name = "textile.shift.assignment.wizard"
    _description = "Assign a Textile Shift"

    shift_id = fields.Many2one("textile.shift", required=True, domain=[("active", "=", True)])
    company_id = fields.Many2one(related="shift_id.company_id")
    date = fields.Date(string="Shift Date", required=True, default=fields.Date.context_today)
    date_to = fields.Date(string="Through Date", help="Leave blank to assign only the shift date.")
    weekdays_only = fields.Boolean(string="Monday to Friday", help="Skip Saturdays and Sundays in this date range.")
    from_manufacturing = fields.Boolean(
        string="Use Manufacturing Time",
        help="Assign employees with completed work-order time entries. Leave Employees blank to include everyone with logged time.",
    )
    manufacturing_scope = fields.Selection(
        [("shift", "Shift Window"), ("day", "Full Day")],
        string="Manufacturing Time Scope", required=True, default="day",
        help="Full Day includes work from all departments between local midnights in the company timezone.",
    )
    all_employees = fields.Boolean(string="All Active Employees in This Company")
    employee_ids = fields.Many2many(
        "hr.employee", string="Employees", domain="[('company_id', '=', company_id)]",
    )

    def action_assign(self):
        self.ensure_one()
        self.check_access("read")
        self.shift_id.check_access("read")
        if not self.shift_id.active:
            raise UserError(_("Choose an active shift."))

        end = self.date_to or self.date
        if end < self.date:
            raise UserError(_("Choose a through date on or after the shift date."))
        dates = [self.date + timedelta(days=offset) for offset in range((end - self.date).days + 1)]
        if self.date_to and self.weekdays_only:
            dates = [day for day in dates if day.weekday() < 5]
        if not dates:
            raise UserError(_("The selected range has no weekdays. Choose another range or include weekends."))

        employee_model = self.env["hr.employee"].with_context(active_test=not self.from_manufacturing)
        employee_domain = [("company_id", "=", self.company_id.id)]
        if not self.from_manufacturing:
            employee_domain.append(("active", "=", True))
        select_employees = (
            bool(self.employee_ids) if self.from_manufacturing else not self.all_employees
        )
        if select_employees:
            employee_domain.append(("id", "in", self.employee_ids.ids))
        employees = employee_model.search(employee_domain)
        if select_employees and set(employees.ids) != set(self.employee_ids.ids):
            raise UserError(_("Choose eligible employees from the shift company."))
        if not employees:
            raise UserError(_("There are no employees to assign."))

        roster = self.env["textile.shift.roster"]
        if self.from_manufacturing and self.manufacturing_scope == "day":
            bounds = {day: roster._get_company_day_bounds(self.company_id, day) for day in dates}
        else:
            bounds = {day: self.shift_id._get_utc_bounds(day) for day in dates}
        if self.from_manufacturing:
            intervals = roster._get_manufacturing_intervals(
                self.company_id, employees, bounds[dates[0]][0], bounds[dates[-1]][1],
            )
            pairs = {
                (day, employee_id)
                for day, (start, end) in bounds.items()
                for employee_id, worked in intervals.items()
                if roster._clip_intervals(worked, start, end)
            }
            if not pairs:
                raise UserError(_("No completed manufacturing work was logged during the selected shifts."))
        else:
            pairs = {(day, employee.id) for day in dates for employee in employees}

        assignments = roster.search([
            ("company_id", "=", self.company_id.id),
            ("date", "in", dates),
            ("employee_id", "in", employees.ids),
            *(
                [("manufacturing_scope", "=", "day")]
                if self.from_manufacturing and self.manufacturing_scope == "day"
                else [("shift_id", "=", self.shift_id.id), ("manufacturing_scope", "!=", "day")]
            ),
        ])
        assignments = assignments.filtered(lambda assignment: (assignment.date, assignment.employee_id.id) in pairs)
        assigned = {(assignment.date, assignment.employee_id.id) for assignment in assignments}
        pending = pairs - assigned
        skipped = 0
        if pending and not self.from_manufacturing:
            leave_intervals = roster._get_approved_leave_intervals(
                self.company_id, employees, bounds[dates[0]][0], bounds[dates[-1]][1],
            )
            unavailable = {
                (day, employee_id)
                for day, employee_id in pending
                if roster._clip_intervals(leave_intervals.get(employee_id, ()), *bounds[day]) == [bounds[day]]
            }
            skipped = len(unavailable)
            pending -= unavailable
            if skipped and not pending and not assignments:
                raise UserError(_("Approved leave covers every selected shift. No assignments were created."))
        new_assignments = [
            {
                "shift_id": self.shift_id.id,
                "company_id": self.company_id.id,
                "date": day,
                "employee_id": employee_id,
                "manufacturing_scope": self.manufacturing_scope if self.from_manufacturing else False,
            }
            for day, employee_id in sorted(pending)
        ]
        if new_assignments:
            assignments |= roster.create(new_assignments)
        action = self.env["ir.actions.actions"]._for_xml_id("textile_hr.textile_roster_action")
        action["domain"] = [("id", "in", assignments.ids)]
        if skipped:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "message": _("Skipped %(count)s shift assignment(s) fully covered by approved leave.", count=skipped),
                    "type": "warning",
                    "next": action,
                },
            }
        return action
