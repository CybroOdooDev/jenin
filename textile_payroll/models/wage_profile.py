from odoo import _, api, fields, models
from odoo.exceptions import UserError

WAGE_TYPES = [("time", "Time"), ("piece", "Piece Rate"), ("hybrid", "Base + Piece Rate")]
PAY_BASES = [("daily", "Daily"), ("monthly", "Monthly"), ("hourly", "Hourly")]


class WageProfile(models.Model):
    _name = "textile.wage.profile"
    _description = "Textile Wage Profile"
    _inherit = ["mail.thread"]
    _check_company_auto = True
    _rec_name = "employee_id"
    _order = "date_from desc, id desc"

    employee_id = fields.Many2one("hr.employee", required=True, check_company=True, tracking=True, ondelete="restrict")
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    wage_type = fields.Selection(WAGE_TYPES, required=True, default="time", tracking=True)
    pay_basis = fields.Selection(PAY_BASES, default="daily", tracking=True)
    base_rate = fields.Monetary(tracking=True, help="Base pay per day, month, or hour, according to the pay basis.")
    default_piece_rate = fields.Monetary(tracking=True, help="Default pay per output unit when the roster rate is empty.")
    date_from = fields.Date(required=True, default=fields.Date.context_today, tracking=True)
    date_to = fields.Date(tracking=True, help="Leave empty if the profile has no end date.")

    _valid_profile = models.Constraint(
        "CHECK ((date_to IS NULL OR date_to >= date_from) AND base_rate >= 0 AND default_piece_rate >= 0 "
        "AND (wage_type = 'piece' OR pay_basis IS NOT NULL))",
        "Check the effective dates and rates. Select a pay basis for time and hybrid wages.",
    )
    _no_overlap = models.Constraint(
        "EXCLUDE USING gist (int8range(employee_id, employee_id::bigint + 1) WITH &&, "
        "daterange(date_from, date_to, '[]') WITH &&)",
        "This employee already has a wage profile covering these dates. Adjust the effective dates.",
    )

    @api.onchange("employee_id")
    def _suggest_wage_type(self):
        if self.employee_id:
            self.company_id = self.employee_id.company_id
            self.wage_type = self.employee_id.department_id.textile_wage_type or "time"

    @api.model_create_multi
    def create(self, vals_list):
        company_id = self.default_get(["company_id"]).get("company_id")
        self.env["textile.payroll.period"]._serialize_companies(
            {vals.get("company_id", company_id) for vals in vals_list}
        )
        return super().create(vals_list)

    def _check_payroll_lock(self, changes=None):
        domain = [
            ("wage_profile_id", "in", self.ids),
            ("payroll_slip_id.state", "in", ("approved", "paid")),
        ]
        slips_domain = [("wage_profile_ids", "in", self.ids), ("state", "in", ("approved", "paid"))]
        if changes and changes.keys() == {"date_to"}:
            end = fields.Date.to_date(changes["date_to"])
            if not end:
                return
            domain.append(("date", ">", end))
            slips_domain.append(("period_id.date_to", ">", end))
        if (self.env["textile.shift.roster"].sudo().search_count(domain, limit=1)
                or self.env["textile.payslip"].sudo().search_count(slips_domain, limit=1)):
            raise UserError(_("This wage profile is used in an approved or paid period. "
                              "Ask a payroll manager to reset the period before changing dates or rates used for pay. "
                              "For future changes, end this profile after its last paid work date and create a new one."))

    def write(self, vals):
        if set(vals) & {"employee_id", "company_id", "wage_type", "pay_basis", "base_rate",
                        "default_piece_rate", "date_from", "date_to"}:
            self.env["textile.payroll.period"]._serialize_companies(self.company_id.ids + [vals.get("company_id")])
            self._check_payroll_lock(vals)
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_if_payroll_locked(self):
        self.env["textile.payroll.period"]._serialize_companies(self.company_id.ids)
        self._check_payroll_lock()


class HrDepartment(models.Model):
    _inherit = "hr.department"

    textile_wage_type = fields.Selection(WAGE_TYPES, string="Suggested Textile Wage Type")


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    textile_wage_profile_ids = fields.One2many("textile.wage.profile", "employee_id", groups="hr.group_hr_user")

    def action_textile_wage_profiles(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("textile_payroll.action_wage_profile")
        action.update(domain=[("employee_id", "=", self.id)], context={
            "default_employee_id": self.id, "default_company_id": self.company_id.id,
            "default_wage_type": self.department_id.textile_wage_type or "time",
        })
        return action
