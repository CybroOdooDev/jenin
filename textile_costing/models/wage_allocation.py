"""Allocate one shift's wages among orders using completed work intervals."""

from collections import defaultdict
from decimal import Decimal


def allocate_shift_wage(wage, shift_start, shift_end, intervals):
    """Return order-to-wage allocations; split simultaneous work time equally.

    Intervals are (order identifier, start, end). Intervals outside the shift,
    incomplete intervals, and nonpositive intervals do not contribute. Multiple
    overlapping logs for the same order count only once.
    """
    if not shift_start or not shift_end or shift_end <= shift_start:
        return {}
    events = defaultdict(lambda: defaultdict(int))
    for order, start, end in intervals:
        if not order or not start or not end:
            continue
        start, end = max(start, shift_start), min(end, shift_end)
        if start >= end:
            continue
        events[start][order] += 1
        events[end][order] -= 1
    active = defaultdict(int)
    durations = defaultdict(Decimal)
    previous = None
    for instant in sorted(events):
        if previous is not None and active:
            seconds = Decimal(str((instant - previous).total_seconds())) / len(active)
            for order in active:
                durations[order] += seconds
        for order, change in events[instant].items():
            active[order] += change
            if not active[order]:
                del active[order]
        previous = instant
    total = sum(durations.values(), Decimal(0))
    if not total:
        return {}
    amount = Decimal(str(wage or 0))
    return {order: amount * duration / total for order, duration in durations.items()}
