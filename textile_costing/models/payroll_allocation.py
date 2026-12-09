"""Allocation arithmetic for approved payroll amounts.

The caller supplies eligible shift hours and the order fractions derived from
completed employee logs. Amounts without a reliable source remain unallocated.
"""
from collections import defaultdict
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP


def split_piece_pay(amount, roster_earnings):
    """Split an approved piece-pay line across its source rosters.

    Return the allocations and unallocated amount without currency rounding.
    """
    amount = Decimal(str(amount or 0))
    weights = {roster: Decimal(str(earnings or 0)) for roster, earnings in roster_earnings.items()
               if roster and Decimal(str(earnings or 0)) > 0}
    total = sum(weights.values(), Decimal(0))
    if not total:
        return {}, amount
    return {roster: amount * weight / total for roster, weight in weights.items()}, Decimal(0)


def round_allocations(allocations, unallocated, currency_increment):
    """Round nonnegative allocations while preserving the rounded slip total."""
    increment = Decimal(str(currency_increment))
    if increment <= 0:
        raise ValueError('Currency increment must be positive')
    values = [(key, Decimal(value)) for key, value in sorted(allocations.items())]
    values.append((None, Decimal(unallocated)))
    if any(value < 0 for _key, value in values):
        raise ValueError('Payroll allocations must be nonnegative')
    rounded = {key: (value / increment).to_integral_value(rounding=ROUND_DOWN) * increment
               for key, value in values}
    target = (sum((value for _key, value in values), Decimal(0)) / increment).to_integral_value(
        rounding=ROUND_HALF_UP) * increment
    remaining = int((target - sum(rounded.values(), Decimal(0))) / increment)
    ranked = sorted(values, key=lambda item: (-(item[1] - rounded[item[0]]), str(item[0])))
    for key, _value in ranked[:remaining]:
        rounded[key] += increment
    return {key: rounded[key] for key in allocations}, rounded[None]


def allocate_approved_pay(base_pay, piece_amounts, shifts):
    """Return allocations and an unallocated balance without currency rounding.

    ``piece_amounts`` maps roster ids to approved amounts; use None for amounts
    that cannot be linked to one roster. ``shifts`` maps roster ids to a pair:
    (eligible logged hours, mapping of order ids to their log-time weights).
    """
    base = Decimal(str(base_pay or 0))
    pieces = {key: Decimal(str(amount or 0)) for key, amount in piece_amounts.items()}
    weights = {}
    for roster_id, (hours, order_weights) in shifts.items():
        valid_orders = {order: Decimal(str(weight)) for order, weight in order_weights.items()
                        if order and Decimal(str(weight)) > 0}
        hours = Decimal(str(hours or 0))
        if hours > 0 and valid_orders:
            weights[roster_id] = (hours, valid_orders)
    total_hours = sum((hours for hours, _orders in weights.values()), Decimal(0))
    allocations = defaultdict(Decimal)
    unallocated = Decimal(0) if total_hours else base
    for roster_id, (hours, orders) in weights.items():
        shift_amount = (base * hours / total_hours if total_hours else Decimal(0)) + pieces.pop(roster_id, Decimal(0))
        total = sum(orders.values(), Decimal(0))
        for order, weight in orders.items():
            allocations[order] += shift_amount * weight / total
    unallocated += sum(pieces.values(), Decimal(0))
    return dict(allocations), unallocated
