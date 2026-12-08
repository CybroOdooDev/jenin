from odoo import _, api, fields, models
from odoo.exceptions import UserError

from . import wage_engine


class ShiftRoster(models.Model):
    _inherit = "textile.shift.roster"

    wage_profile_id = fields.Many2one(
        "textile.wage.profile", compute="_compute_wage_profile_id", store=True, index=True, check_company=True,
    )
    day_wage = fields.Monetary(
        string="Estimated Day Wage", compute="_compute_day_wage",
        help="Current daily or hourly earnings plus piece earnings. Approved amounts are recorded on the payslip.",
    )
    payroll_slip_id = fields.Many2one("textile.payslip", readonly=True, copy=False, index=True,
                                     check_company=True, ondelete="set null")
    payroll_locked = fields.Boolean(compute="_compute_payroll_locked")
    payroll_piece_applicable = fields.Boolean(compute="_compute_payroll_locked")

    @api.depends("payroll_slip_id.state", "wage_profile_id.wage_type")
    def _compute_payroll_locked(self):
        for roster in self:
            roster.payroll_locked = roster.payroll_slip_id.state in ("approved", "paid")
            roster.payroll_piece_applicable = roster.wage_profile_id.wage_type != "time"

    @api.depends("date", "company_id", "employee_id.textile_wage_profile_ids.date_from",
                 "employee_id.textile_wage_profile_ids.date_to", "employee_id.textile_wage_profile_ids.company_id")
    def _compute_wage_profile_id(self):
        for roster in self:
            roster.wage_profile_id = roster.employee_id.textile_wage_profile_ids.filtered(
                lambda profile: profile.company_id == roster.company_id and roster.date
                and profile.date_from <= roster.date and (not profile.date_to or roster.date <= profile.date_to)
            )[:1]

    @api.onchange("employee_id", "company_id", "date", "output_uom_id")
    def _suggest_piece_rate(self):
        for roster in self:
            profile = roster.wage_profile_id
            if roster.output_uom_id and not roster.piece_rate and profile.wage_type in ("piece", "hybrid"):
                roster.piece_rate = profile.default_piece_rate

    def _wage_snapshot(self):
        self.ensure_one()
        profile = self.wage_profile_id
        manufacturing_hours = self.daily_working_hours if self.manufacturing_scope == "day" else self.manufacturing_hours
        if self.manufacturing_scope or manufacturing_hours:
            hours = manufacturing_hours
            attended = hours > 0
        else:
            attendance = self.sudo().attendance_ids
            attended = bool(attendance)
            hours = wage_engine.worked_hours(
                self.start_at, self.end_at, [(a.check_in, a.check_out) for a in attendance], self.shift_id.net_hours,
            )
        return {
            "id": self.id, "date": self.date, "type": profile.wage_type, "basis": profile.pay_basis,
            "base_rate": profile.base_rate, "default_rate": profile.default_piece_rate,
            "quantity": self.output_qty, "rate": self.piece_rate, "unit": self.output_uom_id.id,
            "attended": attended,
            "hours": hours,
        }

    @api.depends("wage_profile_id.wage_type", "wage_profile_id.pay_basis", "wage_profile_id.base_rate",
                 "wage_profile_id.default_piece_rate", "output_qty", "piece_rate", "currency_id.rounding",
                 "manufacturing_scope", "manufacturing_hours", "daily_working_hours",
                 "start_at", "end_at", "shift_id.net_hours", "attendance_ids.check_in", "attendance_ids.check_out")
    def _compute_day_wage(self):
        for roster in self:
            entry = roster._wage_snapshot()
            base, piece = wage_engine.roster_parts(
                entry["type"], entry["basis"], entry["base_rate"], entry["default_rate"],
                entry["quantity"], entry["rate"], entry["attended"], entry["hours"],
            )
            roster.day_wage = float(wage_engine.money(base + piece, roster.currency_id.rounding or 0.01))

    @api.depends("output_qty", "piece_rate", "currency_id.rounding",
                 "wage_profile_id.wage_type", "wage_profile_id.default_piece_rate")
    def _compute_piece_wages(self):
        for roster in self:
            profile = roster.wage_profile_id
            default_rate = profile.default_piece_rate if profile.wage_type in ("piece", "hybrid") else 0
            amount = wage_engine.piece_amount(roster.output_qty, roster.piece_rate, default_rate)
            roster.piece_wages = float(wage_engine.money(amount, roster.currency_id.rounding or 0.01))

    def _check_payroll_lock(self):
        if any(roster.payroll_locked for roster in self.sudo()):
            raise UserError(_("This work entry is on an approved or paid payslip. "
                              "Ask a payroll manager to reset the period before editing its wage inputs."))

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get("payroll_slip_id") for vals in vals_list):
            raise UserError(_("Generate payslips from Payroll Periods to link work entries."))
        company_id = self.default_get(["company_id"]).get("company_id")
        self.env["textile.payroll.period"]._serialize_companies(
            {vals.get("company_id", company_id) for vals in vals_list}
        )
        rosters = super().create([{**vals, "payroll_slip_id": False} for vals in vals_list])
        for roster in rosters:
            profile = roster.wage_profile_id
            if roster.output_uom_id and not roster.piece_rate and profile.wage_type in ("piece", "hybrid"):
                super(ShiftRoster, roster).write({"piece_rate": profile.default_piece_rate})
        return rosters

    def write(self, vals):
        if "payroll_slip_id" in vals:
            raise UserError(_("Use the payroll period actions to change linked work entries."))
        if set(vals) & {"employee_id", "company_id", "shift_id", "date", "output_qty", "output_uom_id", "piece_rate",
                        "attendance_ids", "start_at", "end_at", "manufacturing_scope"}:
            self.env["textile.payroll.period"]._serialize_companies(self.company_id.ids + [vals.get("company_id")])
            self._check_payroll_lock()
        return super().write(vals)

    def _set_payroll_slip(self, slip):
        if slip and any(roster.payroll_slip_id and roster.payroll_slip_id != slip
                        and roster.payroll_slip_id.state != "cancelled" for roster in self):
            raise UserError(_("A work entry is already on another payslip. Cancel its existing payroll period first."))
        self._check_payroll_lock()
        return super().write({"payroll_slip_id": slip.id if slip else False})

    def _serialize_and_check_payroll(self):
        self.env["textile.payroll.period"]._serialize_companies(self.company_id.ids)
        self._check_payroll_lock()

    @api.ondelete(at_uninstall=False)
    def _unlink_if_payroll_locked(self):
        self._serialize_and_check_payroll()


class HrAttendance(models.Model):
    _inherit = "hr.attendance"

    def _link_textile_rosters(self, allowed_rosters=None):
        attendances = self.sudo().filtered(lambda attendance: not attendance.textile_roster_id)
        if not attendances:
            return 0
        self.env["textile.payroll.period"]._serialize_companies(attendances.employee_id.company_id.ids)
        rosters = self.env["textile.shift.roster"].sudo().search([
            ("employee_id", "in", attendances.employee_id.ids),
            ("start_at", "<=", max(attendance.check_out or attendance.check_in for attendance in attendances)),
            ("end_at", ">", min(attendances.mapped("check_in"))),
        ])
        by_employee = rosters.grouped("employee_id")
        linked = 0
        for attendance in attendances:
            candidates = by_employee.get(attendance.employee_id, rosters.browse()).filtered(
                lambda roster: roster.company_id == attendance.employee_id.company_id
                and attendance.check_in < roster.end_at
                and (attendance.check_out > roster.start_at if attendance.check_out
                     else attendance.check_in >= roster.start_at)
            )
            if (len(candidates) == 1 and not candidates.payroll_locked
                    and (allowed_rosters is None or candidates.id in allowed_rosters)):
                attendance.write({"textile_roster_id": candidates.id})
                linked += 1
        return linked

    @api.model_create_multi
    def create(self, vals_list):
        default_roster = self.env.context.get("default_textile_roster_id")
        rosters = self.env["textile.shift.roster"].sudo().browse(
            [roster_id for vals in vals_list if (roster_id := vals.get("textile_roster_id", default_roster))]
        )
        rosters._serialize_and_check_payroll()
        attendances = super().create(vals_list)
        attendances._link_textile_rosters()
        return attendances

    def write(self, vals):
        if set(vals) & {"textile_roster_id", "employee_id", "check_in", "check_out"}:
            rosters = self.sudo().textile_roster_id
            if vals.get("textile_roster_id"):
                rosters |= rosters.browse(vals["textile_roster_id"])
            rosters._serialize_and_check_payroll()
        result = super().write(vals)
        if "textile_roster_id" not in vals and set(vals) & {"employee_id", "check_in", "check_out"}:
            self._link_textile_rosters()
        return result

    @api.ondelete(at_uninstall=False)
    def _unlink_if_payroll_locked(self):
        self.sudo().textile_roster_id._serialize_and_check_payroll()


class TextileShift(models.Model):
    _inherit = "textile.shift"

    def write(self, vals):
        if set(vals) & {"hour_from", "hour_to", "break_minutes", "timezone", "company_id"}:
            self.env["textile.payroll.period"]._serialize_companies(self.company_id.ids + [vals.get("company_id")])
            locked = self.env["textile.shift.roster"].sudo().search_count([
                ("shift_id", "in", self.ids), ("payroll_slip_id.state", "in", ("approved", "paid")),
            ], limit=1)
            if locked:
                raise UserError(_("This shift is used in approved payroll. Create a new shift for future work."))
        return super().write(vals)
