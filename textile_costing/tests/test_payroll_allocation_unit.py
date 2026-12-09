import importlib.util
import unittest
from decimal import Decimal
from pathlib import Path

spec = importlib.util.spec_from_file_location('payroll_allocation', Path(__file__).resolve().parents[1] / 'models' / 'payroll_allocation.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class PayrollAllocationTest(unittest.TestCase):
    def test_piece_pay_split_across_source_rosters(self):
        result, unallocated = module.split_piece_pay(120, {1: 30, 2: 90})
        self.assertEqual(result, {1: Decimal('30'), 2: Decimal('90')})
        self.assertEqual(unallocated, 0)

    def test_piece_pay_without_source_earnings_is_unallocated(self):
        result, unallocated = module.split_piece_pay(50, {1: 0, 2: 0})
        self.assertEqual(result, {})
        self.assertEqual(unallocated, Decimal('50'))

    def test_base_across_shifts_then_orders_and_piece_by_roster(self):
        result, unallocated = module.allocate_approved_pay(1000, {1: 80, 2: 20}, {
            1: (10, {'A': 6, 'B': 4}), 2: (90, {'B': 90}),
        })
        self.assertEqual(result, {'A': Decimal('108'), 'B': Decimal('992')})
        self.assertEqual(unallocated, 0)

    def test_missing_logs_and_unlinked_piece_remain_unallocated(self):
        result, unallocated = module.allocate_approved_pay(100, {1: 20, None: 5}, {1: (0, {})})
        self.assertEqual(result, {})
        self.assertEqual(unallocated, Decimal('125'))

    def test_piece_for_shift_without_logs_is_not_redistributed(self):
        result, unallocated = module.allocate_approved_pay(100, {2: 20}, {1: (1, {'A': 1}), 2: (0, {})})
        self.assertEqual(result, {'A': Decimal('100')})
        self.assertEqual(unallocated, Decimal('20'))

    def test_rounding_preserves_total_across_three_orders(self):
        share = Decimal('100') / 3
        result, unallocated = module.round_allocations({1: share, 2: share, 3: share}, Decimal(0), '0.01')
        self.assertEqual(sum(result.values()) + unallocated, Decimal('100.00'))
        self.assertEqual(sorted(result.values()), [Decimal('33.33'), Decimal('33.33'), Decimal('33.34')])

    def test_rounding_supports_non_cent_currency_increment(self):
        result, unallocated = module.round_allocations({1: Decimal('0.033'), 2: Decimal('0.037')}, Decimal('0.03'), '0.05')
        self.assertEqual(sum(result.values()) + unallocated, Decimal('0.10'))


if __name__ == '__main__':
    unittest.main()
