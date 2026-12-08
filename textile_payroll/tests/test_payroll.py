from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged
from odoo.tests.common import new_test_user


@tagged("post_install", "-at_install")
class TestTextilePayroll(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.employee = cls.env["hr.employee"].create({"name": "Payroll Worker", "company_id": cls.company.id})
        cls.shift = cls.env["textile.shift"].create({
            "name": "Payroll Shift", "timezone": "UTC", "hour_from": 8, "hour_to": 16,
        })
        cls.period = cls.env["textile.payroll.period"].create({
            "date_from": "2026-05-01", "date_to": "2026-05-31",
        })
        cls.roster = cls.env["textile.shift.roster"].create({
            "date": "2026-05-04", "employee_id": cls.employee.id, "shift_id": cls.shift.id,
            "output_uom_id": cls.env.ref("uom.product_uom_unit").id, "output_qty": 20,
        })
        cls.env["hr.attendance"].create({
            "employee_id": cls.employee.id, "textile_roster_id": cls.roster.id,
            "check_in": "2026-05-04 08:00:00", "check_out": "2026-05-04 16:00:00",
        })
        cls.officer = new_test_user(cls.env, login="textile_payroll_officer", groups="hr.group_hr_user")
        cls.manager = new_test_user(cls.env, login="textile_payroll_manager", groups="hr.group_hr_manager")

    def _profile(self):
        return self.env["textile.wage.profile"].create({
            "employee_id": self.employee.id, "wage_type": "hybrid", "base_rate": 100,
            "default_piece_rate": 2, "date_from": "2026-05-01",
        })

    def test_recompute_keeps_manual_line(self):
        self._profile()
        self.period.with_user(self.officer).action_generate()
        slip = self.period.slip_ids
        self.assertEqual(slip.net, 140)
        manual = self.env["textile.payslip.line"].create({
            "slip_id": slip.id, "name": "Advance", "category": "deduction", "amount": 10,
        })
        self.period.with_user(self.officer).action_generate()
        self.assertEqual(self.period.slip_ids, slip)
        self.assertEqual(slip.manual_line_ids, manual)
        self.assertCountEqual(slip.line_ids.mapped("code"), ["BASIC", "PIECE", "MANUAL"])
        self.assertEqual(slip.net, 130)

    def test_missing_profile_blocks_approval(self):
        self.period.action_generate()
        self.assertTrue(self.period.slip_ids.blocking_warning)
        with self.assertRaisesRegex(UserError, "wage profile"):
            self.period.with_user(self.manager).action_approve()

    def test_daily_manufacturing_hours_for_operator_without_login_feed_hourly_pay(self):
        self.company.tz = "Asia/Kolkata"
        self.roster.attendance_ids.unlink()
        self.roster.unlink()
        self.env["hr.employee"].create({
            "name": "Time Entry Supervisor", "company_id": self.company.id, "user_id": self.officer.id,
        })
        self.env["textile.wage.profile"].create({
            "employee_id": self.employee.id, "wage_type": "time", "pay_basis": "hourly",
            "base_rate": 100, "date_from": "2026-05-01",
        })
        product = self.env["product.product"].create({"name": "Test fabric"})
        for department, start, end in (
            ("Knitting", "2026-05-03 17:30:00", "2026-05-03 20:30:00"),
            ("Weaving", "2026-05-03 19:30:00", "2026-05-03 22:30:00"),
            ("Weaving", "2026-05-04 06:00:00", "2026-05-04 09:00:00"),
            ("Knitting", "2026-05-04 10:00:00", False),
        ):
            center = self.env["mrp.workcenter"].create({"name": department})
            production = self.env["mrp.production"].create({"product_id": product.id})
            order = self.env["mrp.workorder"].create({
                "name": department, "workcenter_id": center.id, "production_id": production.id,
            })
            self.env["mrp.workcenter.productivity"].create({
                "workorder_id": order.id, "workcenter_id": center.id, "user_id": self.officer.id,
                "textile_operator_id": self.employee.id,
                "company_id": self.company.id, "loss_id": self.env.ref("mrp.block_reason7").id,
                "date_start": start, "date_end": end,
            })

        wizard = self.env["textile.shift.assignment.wizard"].with_user(self.officer).create({
            "shift_id": self.shift.id, "date": "2026-05-04", "from_manufacturing": True,
        })
        action = wizard.action_assign()
        daily_roster = self.env["textile.shift.roster"].search(action["domain"])
        self.assertEqual(daily_roster.employee_id, self.employee)
        self.assertEqual(daily_roster.daily_working_hours, 7)
        self.assertEqual(wizard.action_assign()["domain"], action["domain"])
        self.period.with_user(self.officer).action_generate()
        slip = self.period.slip_ids
        self.assertEqual((slip.hourly_pay_hours, slip.net), (7, 700))
        self.assertFalse(slip.missing_attendance)

    def test_automatic_attendance_link_and_period_backfill(self):
        self.roster.attendance_ids.unlink()
        attendance = self.env["hr.attendance"].create({
            "employee_id": self.employee.id,
            "check_in": "2026-05-04 08:30:00",
        })
        self.assertEqual(attendance.textile_roster_id, self.roster)
        attendance.write({"textile_roster_id": False})
        self.assertFalse(attendance.textile_roster_id)
        self.period.with_user(self.officer).action_link_attendance()
        self.assertEqual(attendance.textile_roster_id, self.roster)

    def test_approval_requires_recomputing_changed_work(self):
        self._profile()
        self.period.action_generate()
        slip = self.period.slip_ids
        self.assertFalse(self.period.needs_recompute)
        self.roster.write({"output_qty": 25})
        self.period.invalidate_recordset(["needs_recompute"])
        self.assertTrue(self.period.needs_recompute)
        with self.assertRaisesRegex(UserError, "Recompute and review"):
            self.period.with_user(self.manager).action_approve()
        self.assertEqual(slip.net, 140)
        self.period.action_generate()
        self.assertEqual(slip.net, 150)
        self.period.with_user(self.manager).action_approve()

    def test_monthly_rest_days_are_paid_when_enabled(self):
        self.period.pay_monthly_rest_days = True
        self.env["textile.wage.profile"].create({
            "employee_id": self.employee.id, "wage_type": "time", "pay_basis": "monthly",
            "base_rate": 31000, "date_from": "2026-05-01",
        })
        self.env["textile.shift.roster"].create({
            "date": "2026-05-05", "employee_id": self.employee.id, "shift_id": self.shift.id,
        })
        self.period.action_generate()
        slip = self.period.slip_ids
        self.assertEqual((slip.paid_days, slip.paid_rest_days, slip.net), (1, 29, 30000))

    def test_approval_permission_and_paid_lock(self):
        profile = self._profile()
        self.period.action_generate()
        with self.assertRaises(AccessError):
            self.period.with_user(self.officer).action_approve()
        self.period.with_user(self.manager).action_approve()
        with self.assertRaises(UserError):
            self.roster.write({"output_qty": 21})
        with self.assertRaises(UserError):
            profile.write({"base_rate": 101})
        self.period.with_user(self.manager).payment_reference = "Cash"
        self.period.with_user(self.manager).action_mark_paid()
        self.assertTrue(self.period.paid_date)
        with self.assertRaises(UserError):
            self.period.with_user(self.manager).action_reset()
        with self.assertRaises(UserError):
            self.period.with_user(self.manager).action_cancel()

    def test_double_payment_guard(self):
        self._profile()
        self.period.action_generate()
        second = self.env["textile.payroll.period"].create({"date_from": "2026-06-01", "date_to": "2026-06-30"})
        second_slip = self.env["textile.payslip"]._create_generated({
            "period_id": second.id, "employee_id": self.employee.id,
        })
        with self.assertRaisesRegex(UserError, "another payslip"):
            self.roster._set_payroll_slip(second_slip)

    def test_company_isolation(self):
        company = self.env["res.company"].create({"name": "Other Textile Company"})
        Payroll = self.env["textile.payroll.period"].with_company(company)
        other = Payroll.create({"date_from": "2026-05-01", "date_to": "2026-05-31", "company_id": company.id})
        visible = self.env["textile.payroll.period"].with_user(self.officer).with_context(
            allowed_company_ids=[self.company.id],
        ).search([])
        self.assertIn(self.period, visible)
        self.assertNotIn(other, visible)
        with self.assertRaises(AccessError):
            other.with_user(self.officer).with_context(allowed_company_ids=[self.company.id]).action_generate()
