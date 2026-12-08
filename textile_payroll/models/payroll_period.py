import json
from collections import defaultdict
from datetime import timedelta
from hashlib import sha256

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import format_date

from . import wage_engine


class PayrollPeriod(models.Model):
    _name = "textile.payroll.period"
    _description = "Textile Payroll Period"
    _inherit = ["mail.thread"]
    _check_company_auto = True
    _order = "date_from desc, id desc"

    name = fields.Char(compute="_compute_name", store=True)
    date_from = fields.Date(required=True, default=lambda self: self._previous_month()[0], tracking=True)
    date_to = fields.Date(required=True, default=lambda self: self._previous_month()[1], tracking=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    state = fields.Selection([
        ("draft", "Draft"), ("computed", "Computed"), ("approved", "Approved"),
        ("paid", "Paid"), ("cancelled", "Cancelled"),
    ], default="draft", required=True, tracking=True, readonly=True, copy=False)
    include_without_work = fields.Boolean(string="Include Employees Without Work",
                                         help="Include active employees in this company who have no work entries.")
    pay_monthly_rest_days = fields.Boolean(
        string="Pay Monthly Rest Days", tracking=True,
        help="Pay unscheduled dates covered by a monthly wage profile. Enable this only if all work dates are rostered.",
    )
    include_approved_leave = fields.Boolean(
        string="Include Approved Leave", tracking=True,
        help="Use approved time off and the time type's Pay Rate in this period. Leave pay is based on scheduled hours.",
    )
    input_signature = fields.Char(readonly=True, copy=False)
    needs_recompute = fields.Boolean(compute="_compute_needs_recompute")
    slip_ids = fields.One2many("textile.payslip", "period_id")
    slip_count = fields.Integer(compute="_compute_summary")
    total_net = fields.Monetary(compute="_compute_summary")
    has_blocking_warning = fields.Boolean(compute="_compute_summary")
    paid_date = fields.Date(readonly=True, tracking=True, copy=False)
    payment_reference = fields.Char(tracking=True, copy=False)

    _date_order = models.Constraint("CHECK(date_to >= date_from)", "The end date must be on or after the start date.")
    _no_overlap = models.Constraint(
        "EXCLUDE USING gist (int8range(company_id, company_id::bigint + 1) WITH &&, "
        "daterange(date_from, date_to, '[]') WITH &&) WHERE (state <> 'cancelled')",
        "An active payroll period already covers these dates for this company. Choose different dates or cancel it.",
    )

    @api.model
    def _previous_month(self):
        end = fields.Date.context_today(self).replace(day=1) - timedelta(days=1)
        return end.replace(day=1), end

    @api.depends("date_from", "date_to")
    def _compute_name(self):
        for period in self:
            start, end = period.date_from, period.date_to
            period.name = (
                format_date(self.env, start, date_format="MMMM yyyy")
                if start and end and (start.year, start.month) == (end.year, end.month)
                else _("Payroll %(start)s to %(end)s", start=start or "", end=end or "")
            )

    @api.depends("slip_ids.net", "slip_ids.blocking_warning", "currency_id.rounding")
    def _compute_summary(self):
        for period in self:
            period.slip_count = len(period.slip_ids)
            period.total_net = float(wage_engine.sum_money(
                period.slip_ids.mapped("net"), period.currency_id.rounding or 0.01,
            ))
            period.has_blocking_warning = any(period.slip_ids.mapped("blocking_warning"))

    @api.model
    def _serialize_companies(self, company_ids):
        ids = sorted({company_id for company_id in company_ids if company_id})
        if ids:
            # A real row update makes concurrent wage input changes and approvals retry
            # on PostgreSQL's repeatable-read snapshots.
            self.env.cr.execute(
                "UPDATE res_company SET id = id WHERE id IN "
                "(SELECT id FROM res_company WHERE id IN %s ORDER BY id FOR NO KEY UPDATE)",
                (tuple(ids),),
            )

    @api.model_create_multi
    def create(self, vals_list):
        if any(set(vals) & {"state", "slip_ids", "paid_date", "payment_reference", "input_signature"} for vals in vals_list):
            raise UserError(_("Create a draft period, then use the payroll buttons to change its status."))
        return super(PayrollPeriod, self.with_context(
            default_state="draft", default_paid_date=False, default_payment_reference=False, default_slip_ids=[],
            default_input_signature=False,
        )).create(vals_list)

    def write(self, vals):
        if set(vals) & {"state", "slip_ids", "paid_date", "input_signature"}:
            raise UserError(_("Use the payroll period buttons to change its status or generate payslips."))
        self._serialize_companies(self.company_id.ids)
        if set(vals) & {"date_from", "date_to", "company_id", "include_without_work"} and any(
            period.state != "draft" for period in self
        ):
            raise UserError(_("Edit the dates, company, and inclusion option while the period is in draft."))
        if set(vals) & {"pay_monthly_rest_days", "include_approved_leave"} and any(
            period.state not in ("draft", "computed") for period in self
        ):
            raise UserError(_("Change the rest-day and leave settings before approving the period."))
        if "payment_reference" in vals:
            self._require_manager()
            if any(period.state != "approved" for period in self):
                raise UserError(_("Enter a payment reference on an approved period before marking it as paid."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_if_payroll_locked(self):
        self._serialize_companies(self.company_id.ids)
        if any(period.state not in ("draft", "cancelled") for period in self):
            raise UserError(_("Cancel the open period before deleting it. Paid periods are retained."))

    @api.model
    def _aggregate_by(self, model, domain, field):
        return {key.id: records for key, records in self.env[model]._read_group(
            domain, [field], ["id:recordset"],
        )}

    def _roster_domain(self):
        return [("company_id", "=", self.company_id.id), ("date", ">=", self.date_from), ("date", "<=", self.date_to)]

    def _leave_inputs(self):
        self.ensure_one()
        roster = self.env["textile.shift.roster"]
        days = [self.date_from + timedelta(days=offset) for offset in range((self.date_to - self.date_from).days + 1)]
        bounds = {day: roster._get_company_day_bounds(self.company_id, day) for day in days}
        start, end = bounds[days[0]][0], bounds[days[-1]][1]
        leaves = roster._get_approved_leaves(self.company_id, start, end).filtered(
            lambda leave: leave.work_entry_type_id.count_as == "absence",
        )
        work = roster._get_manufacturing_intervals(self.company_id, leaves.employee_id, start, end)
        results = defaultdict(list)
        scheduled_hours = {}
        public_holidays = [
            ("resource_id", "=", False),
            ("company_id", "=", self.company_id.id),
            ("count_as", "=", "absence"),
        ]
        for leave in leaves.sorted("id"):
            leave_start, leave_end = leave.date_from, leave.date_to
            employee = leave.employee_id
            time_type = leave.work_entry_type_id
            calendar = leave.resource_calendar_id or employee.resource_calendar_id
            for day, (day_start, day_end) in bounds.items():
                left, right = max(leave_start, day_start), min(leave_end, day_end)
                if left >= right:
                    continue
                conflict = bool(roster._clip_intervals(work.get(employee.id, ()), left, right))
                hours = day_hours = 0
                if calendar:
                    key = employee.id, calendar.id, day
                    if key not in scheduled_hours:
                        scheduled_hours[key] = employee._get_work_days_data_batch(
                            day_start, day_end, compute_leaves=False, calendar=calendar,
                        )[employee.id]["hours"]
                    day_hours = scheduled_hours[key]
                    hours = employee._get_work_days_data_batch(
                        left, right, calendar=calendar,
                        compute_leaves=not time_type.include_public_holidays_in_duration,
                        domain=public_holidays,
                    )[employee.id]["hours"]
                if hours or conflict:
                    results[employee.id].append({
                        "leave_id": leave.id, "date": day, "hours": hours,
                        "fraction": min(1, hours / day_hours) if day_hours else 0,
                        "rate": 0 if time_type.unpaid else max(0, time_type.amount_rate),
                        "conflict": conflict,
                    })
        return results

    def _payroll_inputs(self):
        self.ensure_one()
        by_employee = self._aggregate_by("textile.shift.roster", self._roster_domain(), "employee_id")
        employees = self.env["hr.employee"].browse(list(by_employee))
        if self.include_without_work:
            employees |= employees.search([("company_id", "=", self.company_id.id)])
        leave_by_employee = self._leave_inputs() if self.include_approved_leave else {}
        employees |= employees.browse(list(leave_by_employee))
        inputs = []
        for employee in employees.sorted("id"):
            rosters = by_employee.get(employee.id, self.env["textile.shift.roster"])
            # Work-order log edits can change the inputs without a write to the roster.
            rosters.invalidate_recordset(["manufacturing_hours", "daily_working_hours"], flush=False)
            entries = [roster._wage_snapshot() for roster in rosters.sorted("id")]
            profiles = employee.textile_wage_profile_ids.filtered(
                lambda profile: profile.company_id == self.company_id and profile.date_from <= self.date_to
                and (not profile.date_to or profile.date_to >= self.date_from)
            )
            monthly_profiles = profiles.filtered(
                lambda profile: profile.pay_basis == "monthly" and profile.wage_type in ("time", "hybrid")
            ) if self.pay_monthly_rest_days else profiles.browse()
            leave_entries = []
            leave_profiles = profiles.browse()
            for leave_entry in leave_by_employee.get(employee.id, ()):
                day = leave_entry["date"]
                profile = profiles.filtered(
                    lambda profile: profile.date_from <= day and (not profile.date_to or profile.date_to >= day)
                )[:1]
                leave_profiles |= profile
                leave_entries.append({
                    **leave_entry, "type": profile.wage_type, "basis": profile.pay_basis,
                    "base_rate": profile.base_rate, "profile_id": profile.id,
                })
            if rosters:
                profiles = rosters.wage_profile_id | monthly_profiles | leave_profiles
            rest_rates = wage_engine.monthly_rest_rates(
                self.date_from, self.date_to,
                [entry["date"] for entry in entries] + [entry["date"] for entry in leave_entries if entry["hours"]],
                [(profile.date_from, profile.date_to, profile.base_rate) for profile in monthly_profiles.sorted("id")],
            )
            inputs.append((employee, rosters, entries, profiles.sorted("id"), rest_rates, leave_entries))
        return employees, inputs

    def _sign_inputs(self, inputs):
        payload = [
            (
                employee.id, employee.department_id.id, entries,
                [(profile.id, profile.wage_type, profile.pay_basis, profile.date_from,
                  profile.date_to, profile.base_rate, profile.default_piece_rate) for profile in profiles],
                rest_rates,
                *([leave_entries] if leave_entries else []),
            )
            for employee, _rosters, entries, profiles, rest_rates, leave_entries in inputs
        ]
        data = (self.date_from, self.date_to, self.currency_id.rounding, self.pay_monthly_rest_days, payload)
        return sha256(json.dumps(data, default=str, sort_keys=True).encode()).hexdigest()

    @api.depends("state", "input_signature", "pay_monthly_rest_days", "include_approved_leave")
    def _compute_needs_recompute(self):
        for period in self:
            period.needs_recompute = (
                period.state == "computed"
                and period.input_signature != period._sign_inputs(period._payroll_inputs()[1])
            )

    def _refresh_payslips(self, employees, inputs):
        existing = {slip.employee_id.id: slip for slip in self.slip_ids}
        open_slips = self.slip_ids.filtered(lambda slip: slip.state not in ("approved", "paid"))
        obsolete = open_slips.filtered(lambda slip: slip.employee_id not in employees)
        if obsolete.manual_line_ids:
            raise UserError(_("A payslip without current work entries has manual lines. "
                              "Remove those manual lines or include employees without work before recomputing."))
        open_slips.roster_ids._set_payroll_slip(False)
        obsolete.unlink()
        lines = self.env["textile.payslip.line"]
        open_slips.exists().system_line_ids._unlink_system()
        new_lines = []
        for employee, rosters, entries, profiles, rest_rates, leave_entries in inputs:
            slip = existing.get(employee.id)
            if slip and slip.state in ("approved", "paid"):
                continue
            types = set(profiles.mapped("wage_type"))
            latest_profile = profiles.sorted("date_from", reverse=True)[:1]
            result = wage_engine.period_amounts(
                entries, (self.date_to - self.date_from).days + 1, self.currency_id.rounding, rest_rates,
                leave_entries=leave_entries, pay_monthly_rest_days=self.pay_monthly_rest_days,
            )
            leave_fractions = defaultdict(float)
            for entry in leave_entries:
                leave_fractions[entry["date"]] += entry["fraction"]
            values = {
                "department_id": employee.department_id.id,
                "wage_type": latest_profile.wage_type,
                "paid_days": result["days"], "hourly_pay_hours": float(result["hourly_pay_hours"]),
                "paid_leave_hours": float(result["paid_leave_hours"]),
                "unpaid_leave_hours": float(result["unpaid_leave_hours"]),
                "manufacturing_leave_conflict": any(entry["conflict"] for entry in leave_entries),
                "output_qty": float(result["quantity"]),
                "paid_rest_days": result["rest_days"], "wage_profile_ids": [fields.Command.set(profiles.ids)],
                "missing_profile": not profiles or any(not entry["type"] for entry in entries + leave_entries),
                "missing_piece_inputs": any(
                    entry["quantity"] and entry["type"] in ("piece", "hybrid")
                    and (not entry["unit"] or not (entry["rate"] or entry["default_rate"])) for entry in entries
                ),
                "missing_attendance": any(
                    not entry["attended"] and leave_fractions[entry["date"]] < 1 for entry in entries
                ),
            }
            if slip:
                slip._write_generated(values)
            else:
                slip = self.env["textile.payslip"]._create_generated({
                    **values, "period_id": self.id, "employee_id": employee.id,
                })
            rosters._set_payroll_slip(slip)
            for code, key, name, sequence, qty, rate in (
                ("BASIC", "basic", _("Base Pay"), 10, 1, result["basic"]),
                ("PIECE", "piece", _("Piece Pay"), 20, result["quantity"], result["rate"]),
            ):
                if result[key + "_sources"] or (code == "BASIC" and types & {"time", "hybrid"}) or (
                    code == "PIECE" and types & {"piece", "hybrid"}
                ):
                    new_lines.append({
                        "slip_id": slip.id, "code": code, "name": name, "sequence": sequence, "category": "earning",
                        "qty": float(qty), "rate": float(rate), "amount": float(result[key]),
                        "roster_ids": [fields.Command.set(result[key + "_sources"])],
                    })
            if result["leave_pay"]:
                new_lines.append({
                    "slip_id": slip.id, "code": "LEAVE", "name": _("Paid Leave"), "sequence": 15,
                    "category": "earning", "qty": 1,
                    "rate": float(result["leave_pay"]), "amount": float(result["leave_pay"]),
                })
        if new_lines:
            lines._create_system(new_lines)

    def _require_manager(self):
        if not self.env.user.has_group("hr.group_hr_manager"):
            raise AccessError(_("Only an HR manager can perform this payroll action."))

    def _check_action(self, states, manager=False):
        self.ensure_one()
        self.check_access("write")
        if manager:
            self._require_manager()
        self._serialize_companies(self.company_id.ids)
        if self.state not in states:
            raise UserError(_("This payroll action is unavailable in the current state. Refresh and review its status."))

    def action_generate(self):
        self._check_action(("draft", "computed"))
        employees, inputs = self._payroll_inputs()
        self._refresh_payslips(employees, inputs)
        return super().write({"state": "computed", "input_signature": self._sign_inputs(inputs)})

    def action_link_attendance(self):
        self._check_action(("draft", "computed"))
        rosters = self.env["textile.shift.roster"].search(self._roster_domain())
        if not rosters:
            raise UserError(_("Add work entries to this payroll period before linking attendance."))
        starts = rosters.mapped("start_at")
        ends = rosters.mapped("end_at")
        attendances = self.env["hr.attendance"].sudo().search([
            ("employee_id", "in", rosters.employee_id.ids),
            ("employee_id.company_id", "=", self.company_id.id),
            ("textile_roster_id", "=", False),
            ("check_in", "<", max(ends)),
            "|", ("check_out", ">", min(starts)),
            "&", ("check_out", "=", False), ("check_in", ">=", min(starts)),
        ])
        count = attendances._link_textile_rosters(set(rosters.ids))
        self.invalidate_recordset(["needs_recompute"])
        self.message_post(body=_("Linked %(count)s attendance records to unique shifts.", count=count))
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_approve(self):
        self._check_action(("computed",), manager=True)
        if self.input_signature != self._sign_inputs(self._payroll_inputs()[1]):
            raise UserError(_("Payroll inputs changed after the last calculation. Recompute and review the payslips before approving."))
        if not self.slip_ids:
            raise UserError(_("This period has no payslips. Add work entries and recompute before approving."))
        blocked = self.slip_ids.filtered("blocking_warning")
        if blocked:
            raise UserError("\n\n".join(
                _("%(employee)s: %(warning)s", employee=slip.employee_id.name, warning=slip.warning_text)
                for slip in blocked
            ))
        super().write({"state": "approved"})
        self.message_post(body=_("Approved by %(user)s. %(count)s payslips, total net pay %(amount)s %(currency)s.",
                                 user=self.env.user.display_name, count=self.slip_count,
                                 amount=self.total_net, currency=self.currency_id.name))
        self._post_payment_hooks()

    def action_reset(self):
        self._check_action(("approved",), manager=True)
        return super().write({"state": "computed", "payment_reference": False})

    def action_mark_paid(self):
        self._check_action(("approved",), manager=True)
        if not (self.payment_reference or "").strip():
            raise UserError(_("Enter a payment reference, such as a bank batch or Cash, and try again."))
        super().write({"state": "paid", "paid_date": fields.Date.context_today(self)})
        self.message_post(body=_("Marked paid by %(user)s. Payment reference: %(reference)s.",
                                 user=self.env.user.display_name, reference=self.payment_reference))
        self._post_payment_hooks()

    def action_cancel(self):
        self._check_action(("draft", "computed"), manager=True)
        self.slip_ids.roster_ids._set_payroll_slip(False)
        return super().write({"state": "cancelled"})

    def _post_payment_hooks(self):
        """Extension point called after approval and after marking the period paid."""

    def action_payslips(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("textile_payroll.action_payslip")
        action.update(domain=[("period_id", "=", self.id)], context={"search_default_group_department": 1})
        return action

    def _department_register(self):
        self.ensure_one()
        groups = defaultdict(lambda: self.env["textile.payslip"])
        for slip in self.slip_ids:
            groups[slip.department_id] |= slip
        return [
            (department.name or _("No department"), slips, float(wage_engine.sum_money(
                slips.mapped("net"), self.currency_id.rounding,
            )))
            for department, slips in sorted(groups.items(), key=lambda item: item[0].name or "")
        ]
