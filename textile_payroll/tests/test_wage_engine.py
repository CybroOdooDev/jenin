from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from datetime import date, datetime
import unittest


spec = spec_from_file_location("wage_engine", Path(__file__).resolve().parents[1] / "models/wage_engine.py")
engine = module_from_spec(spec)
spec.loader.exec_module(engine)


class TestWageEngine(unittest.TestCase):
    def entry(self, day, **overrides):
        return {
            "id": day, "date": day, "basis": "daily", "type": "time",
            "base_rate": 500, "default_rate": 0, "quantity": 0, "rate": 0,
            "unit": 1, "attended": True, "hours": 8, **overrides,
        }

    def test_daily(self):
        entries = [self.entry(day) for day in range(1, 21)]
        entries += [self.entry(20), self.entry(21, attended=False)]
        result = engine.period_amounts(entries, 30, 0.01)
        self.assertEqual((result["days"], result["basic"]), (20, 10000))

    def test_monthly_mid_period(self):
        entries = [self.entry(day, basis="monthly", base_rate=30000) for day in range(16, 31)]
        self.assertEqual(engine.period_amounts(entries, 30, 0.01)["basic"], 15000)

    def test_monthly_rounds_after_prorating(self):
        entries = [self.entry(day, basis="monthly", base_rate=0.11) for day in range(1, 4)]
        self.assertEqual(str(engine.period_amounts(entries, 6, 0.01)["basic"]), "0.06")

    def test_monthly_pays_unscheduled_dates_and_excludes_absences(self):
        start, end = date(2026, 5, 1), date(2026, 5, 31)
        scheduled = [date(2026, 5, day) for day in range(1, 27)]
        entries = [self.entry(day, basis="monthly", base_rate=31000, attended=index != 10)
                   for index, day in enumerate(scheduled)]
        rest_rates = engine.monthly_rest_rates(start, end, scheduled, [(start, False, 31000)])
        result = engine.period_amounts(entries, 31, 0.01, rest_rates)
        self.assertEqual((result["days"], result["rest_days"], result["basic"]), (25, 5, 30000))
        entries[10]["attended"] = True
        self.assertEqual(engine.period_amounts(entries, 31, 0.01, rest_rates)["basic"], 31000)

    def test_monthly_rest_days_respect_profile_start(self):
        start, end = date(2026, 5, 1), date(2026, 5, 31)
        rest_rates = engine.monthly_rest_rates(start, end, [], [(date(2026, 5, 21), False, 31000)])
        self.assertEqual(len(rest_rates), 11)

    def test_piece_default(self):
        entry = self.entry(1, type="piece", quantity=120, default_rate=2.5)
        result = engine.period_amounts([entry], 30, 0.01)
        self.assertEqual(result["piece"], 300)
        self.assertEqual(result["rate"], 2.5)

    def test_hybrid(self):
        entry = self.entry(1, type="hybrid", quantity=100, rate=3)
        result = engine.period_amounts([entry], 30, 0.01)
        self.assertEqual(result["basic"] + result["piece"], 800)

    def test_hourly_overlap_cap(self):
        def hour(value):
            return datetime(2026, 5, 1, value)
        hours = engine.worked_hours(hour(8), hour(16), [(hour(7), hour(12)), (hour(10), hour(17))], 7)
        self.assertEqual(hours, 7)
        self.assertEqual(engine.roster_parts("time", "hourly", 100, 0, 0, 0, True, hours)[0], 700)

    def test_hourly_paid_and_unpaid_leave_are_separate_from_work(self):
        worked = self.entry(1, type="hybrid", basis="hourly", base_rate=100, hours=2, quantity=5, rate=2)
        leave = {"date": 1, "type": "hybrid", "basis": "hourly", "base_rate": 100, "hours": 4, "fraction": 0.5}
        result = engine.period_amounts(
            [worked], 31, 0.01, leave_entries=[{**leave, "rate": 0.5}, {**leave, "date": 2, "rate": 0}],
        )
        self.assertEqual((result["basic"], result["leave_pay"], result["piece"]), (200, 200, 10))
        self.assertEqual((result["hourly_pay_hours"], result["paid_leave_hours"], result["unpaid_leave_hours"]), (2, 4, 4))

    def test_partial_daily_leave_only_replaces_leave_fraction(self):
        worked = self.entry(1, base_rate=800)
        leave = {"date": 1, "type": "time", "basis": "daily", "base_rate": 800, "hours": 2, "fraction": 0.25}
        result = engine.period_amounts([worked], 31, 0.01, leave_entries=[{**leave, "rate": 1}])
        self.assertEqual((result["basic"], result["leave_pay"]), (600, 200))
        result = engine.period_amounts([worked], 31, 0.01, leave_entries=[{**leave, "rate": 0}])
        self.assertEqual((result["basic"], result["leave_pay"]), (600, 0))

    def test_partial_monthly_unpaid_leave_on_date_without_roster(self):
        leave = {"date": 1, "type": "time", "basis": "monthly", "base_rate": 31000,
                 "hours": 4, "fraction": 0.5, "rate": 0}
        result = engine.period_amounts(
            [], 31, 0.01, [31000] * 30, leave_entries=[leave], pay_monthly_rest_days=True,
        )
        self.assertEqual((result["basic"], result["leave_pay"], result["rest_days"]), (30500, 0, 30))

    def test_full_paid_leave_earns_daily_pay_without_roster(self):
        leave = {"date": 1, "type": "time", "basis": "daily", "base_rate": 800,
                 "hours": 8, "fraction": 1, "rate": 1}
        result = engine.period_amounts([], 31, 0.01, leave_entries=[leave])
        self.assertEqual((result["basic"], result["leave_pay"], result["days"]), (0, 800, 0))

    def test_rounding_and_warnings(self):
        self.assertEqual(str(engine.money("1.025", "0.05")), "1.05")
        self.assertEqual(engine.warnings(True, False, True, -1), [
            ("profile", True), ("negative", True), ("attendance", False),
        ])


if __name__ == "__main__":
    unittest.main()
