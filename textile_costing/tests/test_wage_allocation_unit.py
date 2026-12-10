import importlib.util
import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

spec = importlib.util.spec_from_file_location('wage_allocation', Path(__file__).resolve().parents[1] / 'models' / 'wage_allocation.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class WageAllocationTest(unittest.TestCase):
    def test_shift_allocation_proportional_to_hours(self):
        start = datetime(2026, 1, 1, 8)
        end = start + timedelta(hours=8)
        result = module.allocate_shift_wage(800, start, end, [
            (1, start, start + timedelta(hours=2)),
            (2, start + timedelta(hours=2), end),
        ])
        self.assertEqual(result, {1: Decimal('200'), 2: Decimal('600')})

    def test_clips_and_splits_overlaps_without_duplicate_time(self):
        start = datetime(2026, 1, 1, 8)
        end = start + timedelta(hours=2)
        result = module.allocate_shift_wage(200, start, end, [
            (1, start - timedelta(hours=1), end),
            (1, start, end),
            (2, start + timedelta(hours=1), end + timedelta(hours=1)),
            (3, None, end),
        ])
        self.assertEqual(result, {1: Decimal('150'), 2: Decimal('50')})

    def test_no_eligible_time_is_unallocated(self):
        start = datetime(2026, 1, 1, 8)
        self.assertEqual(module.allocate_shift_wage(100, start, start + timedelta(hours=1), []), {})

    def test_only_time_inside_shift_is_allocated(self):
        start = datetime(2026, 1, 1, 8)
        end = start + timedelta(hours=4)
        result = module.allocate_shift_wage(400, start, end, [
            (1, start - timedelta(hours=2), start + timedelta(hours=1)),
            (2, start + timedelta(hours=1), end + timedelta(hours=3)),
            (3, end, end + timedelta(hours=1)),
        ])
        self.assertEqual(result, {1: Decimal('100'), 2: Decimal('300')})


if __name__ == '__main__':
    unittest.main()
