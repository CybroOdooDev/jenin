from odoo import _, api, fields, models
from odoo.exceptions import UserError

from . import wage_engine
from .wage_profile import WAGE_TYPES


class Payslip(models.Model):
    _name = "textile.payslip"
    _description = "Textile Payslip"
    _rec_name = "employee_id"
    _order = "period_id desc, department_id, employee_id"
    _check_company_auto = True

    period_id = fields.Many2one("textile.payroll.period", required=True, check_company=True, ondelete="cascade")
    employee_id = fields.Many2one("hr.employee", required=True, check_company=True, ondelete="restrict")
    department_id = fields.Many2one("hr.department", check_company=True, readonly=True)
    company_id = fields.Many2one(related="period_id.company_id", store=True, index=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    state = fields.Selection(related="period_id.state", store=True)
    wage_type = fields.Selection(WAGE_TYPES, readonly=True)
    paid_days = fields.Integer(string="Worked Days", readonly=True)
    hourly_pay_hours = fields.Float(string="Hourly Pay Hours", readonly=True)
    paid_leave_hours = fields.Float(string="Paid Leave Hours", readonly=True)
    unpaid_leave_hours = fields.Float(string="Unpaid Leave Hours", readonly=True)
    manufacturing_leave_conflict = fields.Boolean(readonly=True)
    paid_rest_days = fields.Integer(string="Paid Rest Days", readonly=True)
    wage_profile_ids = fields.Many2many("textile.wage.profile", readonly=True, check_company=True)
    output_qty = fields.Float(readonly=True)
    roster_ids = fields.One2many("textile.shift.roster", "payroll_slip_id", string="Work Entries")
    line_ids = fields.One2many("textile.payslip.line", "slip_id")
    manual_line_ids = fields.One2many("textile.payslip.line", "slip_id", domain=[("code", "=", "MANUAL")])
    system_line_ids = fields.One2many("textile.payslip.line", "slip_id", domain=[("code", "!=", "MANUAL")])
    gross = fields.Monetary(compute="_compute_totals", store=True)
    deductions = fields.Monetary(compute="_compute_totals", store=True)
    net = fields.Monetary(compute="_compute_totals", store=True)
    missing_profile = fields.Boolean(readonly=True)
    missing_piece_inputs = fields.Boolean(readonly=True)
    missing_attendance = fields.Boolean(readonly=True)
    warning_text = fields.Text(compute="_compute_warning", store=True)
    blocking_warning = fields.Boolean(compute="_compute_warning", store=True)
    has_warning = fields.Boolean(compute="_compute_warning", store=True)

    _unique_slip = models.Constraint(
        "UNIQUE(employee_id, period_id, company_id)", "This employee already has a payslip in this period.",
    )

    @api.depends("line_ids.amount", "line_ids.category", "currency_id.rounding")
    def _compute_totals(self):
        for slip in self:
            amounts = wage_engine.totals(
                [(line.category, line.amount) for line in slip.line_ids], slip.currency_id.rounding or 0.01,
            )
            slip.gross, slip.deductions, slip.net = map(float, amounts)

    @api.depends("missing_profile", "missing_piece_inputs", "missing_attendance", "manufacturing_leave_conflict", "net",
                 "employee_id.name", "period_id.name")
    def _compute_warning(self):
        for slip in self:
            messages = {
                "profile": _("%(employee)s has no wage profile for some or all of %(period)s. "
                             "Create or correct the effective profile under Payroll → Wage Profiles.",
                             employee=slip.employee_id.name, period=slip.period_id.name),
                "piece": _("Work entries contain output without a unit or piece rate. "
                           "Open Work Entries and specify both before recomputing."),
                "negative": _("Deductions exceed earnings. Review the earnings and manual deductions."),
                "attendance": _("Some work entries have no qualifying manufacturing time or attendance. Review Work Entries."),
                "leave_conflict": _("Manufacturing time overlaps approved leave. Resolve the time entry or leave request and regenerate this payslip."),
                "zero": _("Net pay is zero. Check attendance, production and wage rates."),
            }
            warnings = wage_engine.warnings(
                slip.missing_profile, slip.missing_piece_inputs, slip.missing_attendance, slip.net,
            )
            if slip.manufacturing_leave_conflict:
                warnings.append(("leave_conflict", True))
            slip.warning_text = "\n".join(messages[code] for code, _blocking in warnings)
            slip.blocking_warning = any(blocking for _code, blocking in warnings)
            slip.has_warning = bool(warnings)

    @api.model_create_multi
    def create(self, vals_list):
        raise UserError(_("Use Generate Payslips on a payroll period to create payslips."))

    @api.model
    def _create_generated(self, values):
        return super().create(values)

    def write(self, vals):
        if set(vals) - {"manual_line_ids"} or any(slip.state not in ("draft", "computed") for slip in self):
            raise UserError(_("Only manual lines on open payslips are editable. Use the payroll period to recompute."))
        return super().write(vals)

    def _write_generated(self, vals):
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_if_payroll_locked(self):
        self.env["textile.payroll.period"]._serialize_companies(self.company_id.ids)
        if any(slip.state not in ("draft", "computed", "cancelled") for slip in self):
            raise UserError(_("Approved or paid payslips are locked. Reset the approved period first."))

    def action_work_entries(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("textile_hr.textile_roster_action")
        action["domain"] = [("payroll_slip_id", "=", self.id)]
        return action


class PayslipLine(models.Model):
    _name = "textile.payslip.line"
    _description = "Textile Payslip Line"
    _order = "sequence, id"
    _check_company_auto = True

    slip_id = fields.Many2one("textile.payslip", required=True, ondelete="cascade", check_company=True, index=True)
    company_id = fields.Many2one(related="slip_id.company_id", store=True, index=True)
    currency_id = fields.Many2one(related="slip_id.currency_id")
    sequence = fields.Integer(default=50)
    category = fields.Selection([("earning", "Earning"), ("deduction", "Deduction")], default="earning", required=True)
    code = fields.Char(default="MANUAL", required=True)
    name = fields.Char(required=True)
    qty = fields.Float(string="Quantity", default=1)
    rate = fields.Monetary()
    amount = fields.Monetary(required=True, help="Enter the amount for manual earnings or deductions.")
    roster_ids = fields.Many2many("textile.shift.roster", string="Source Work Entries", check_company=True)

    _positive_values = models.Constraint(
        "CHECK(qty >= 0 AND rate >= 0 AND amount >= 0)", "Enter nonnegative quantities, rates, and amounts.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        defaults = self.default_get(["slip_id"])
        vals_list = [{"slip_id": defaults.get("slip_id"), **vals} for vals in vals_list]
        slips = self.env["textile.payslip"].browse([vals.get("slip_id") for vals in vals_list if vals.get("slip_id")])
        slips.check_access("write")
        self.env["textile.payroll.period"]._serialize_companies(slips.company_id.ids)
        if any(vals.get("code", "MANUAL") != "MANUAL" or "roster_ids" in vals for vals in vals_list) or any(
            slip.state not in ("draft", "computed") for slip in slips
        ):
            raise UserError(_("Add manual lines to open payslips only. Generate system lines from the payroll period."))
        return super().create([{**vals, "code": "MANUAL", "roster_ids": []} for vals in vals_list])

    @api.model
    def _create_system(self, vals_list):
        return super().create(vals_list)

    def write(self, vals):
        self._check_manual()
        if set(vals) & {"code", "slip_id", "roster_ids"}:
            raise UserError(_("Create a new manual line to change its payslip. System fields are managed by payroll."))
        return super().write(vals)

    def _check_manual(self):
        self.slip_id.check_access("write")
        self.env["textile.payroll.period"]._serialize_companies(self.company_id.ids)
        if any(line.code != "MANUAL" or line.slip_id.state not in ("draft", "computed") for line in self):
            raise UserError(_("Only manual lines on open payslips can be changed."))

    def unlink(self):
        self._check_manual()
        return super().unlink()

    def _unlink_system(self):
        return super().unlink()
