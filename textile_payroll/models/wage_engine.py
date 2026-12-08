"""Stage 1 wage calculations independent of the Odoo ORM."""

from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP


def decimal(value):
    return Decimal(str(value or 0))


def money(value, increment):
    increment = decimal(increment)
    return (decimal(value) / increment).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * increment


def worked_hours(start, end, intervals, net_hours):
    if not start or not end:
        return Decimal(0)
    covered_until = start
    seconds = Decimal(0)
    for check_in, check_out in sorted((a, b) for a, b in intervals if a and b):
        left = max(start, covered_until, check_in)
        right = min(end, check_out)
        if right > left:
            seconds += decimal((right - left).total_seconds())
            covered_until = right
    return min(seconds / 3600, decimal(net_hours))


def piece_amount(output, rate, default_rate):
    return decimal(output) * decimal(rate or default_rate)


def roster_parts(wage_type, basis, base_rate, default_piece_rate, output, rate, attended, hours):
    base = piece = Decimal(0)
    if wage_type in ("time", "hybrid") and attended:
        if basis == "daily":
            base = decimal(base_rate)
        elif basis == "hourly":
            base = decimal(base_rate) * decimal(hours)
    if wage_type in ("piece", "hybrid"):
        piece = piece_amount(output, rate, default_piece_rate)
    return base, piece


def monthly_day(rate, period_days):
    return decimal(rate) / period_days


def totals(lines, increment):
    gross = deductions = Decimal(0)
    for category, amount in lines:
        if category == "earning":
            gross += money(amount, increment)
        else:
            deductions += money(amount, increment)
    return gross, deductions, gross - deductions


def sum_money(amounts, increment):
    return sum((money(amount, increment) for amount in amounts), Decimal(0))


def warnings(missing_profile, missing_piece_inputs, missing_attendance, net):
    return [
        (code, blocking)
        for code, condition, blocking in (
            ("profile", missing_profile, True),
            ("piece", missing_piece_inputs, True),
            ("negative", net < 0, True),
            ("attendance", missing_attendance, False),
            ("zero", net == 0, False),
        )
        if condition
    ]


def monthly_rest_rates(start, end, scheduled_dates, profiles):
    """Pay dates covered by a monthly profile when no work was scheduled."""
    scheduled = set(scheduled_dates)
    return [
        rate
        for date_from, date_to, rate in profiles
        for offset in range((min(end, date_to or end) - max(start, date_from)).days + 1)
        if max(start, date_from) + timedelta(days=offset) not in scheduled
    ]


def leave_amounts(leave_entries, roster_dates, daily_dates, period_days, pay_monthly_rest_days):
    paid_hours = unpaid_hours = leave_pay = adjustment = Decimal(0)
    covered = {}
    for entry in leave_entries:
        hours = decimal(entry["hours"])
        rate = decimal(entry["rate"])
        if rate:
            paid_hours += hours
        else:
            unpaid_hours += hours
        if not hours or entry["type"] not in ("time", "hybrid"):
            continue
        base_rate = decimal(entry["base_rate"])
        basis = entry["basis"]
        if basis == "hourly":
            leave_pay += hours * base_rate * rate
            continue
        if basis == "monthly":
            base_rate = monthly_day(base_rate, period_days)
        key = entry["date"], basis
        previous_fraction = covered.get(key, Decimal(0))
        fraction = min(decimal(entry["fraction"]), 1 - previous_fraction)
        leave_pay += base_rate * fraction * rate
        if key in daily_dates:
            adjustment -= base_rate * fraction
        elif basis == "monthly" and pay_monthly_rest_days and entry["date"] not in roster_dates:
            # Replace the ordinary rest-day credit with its non-leave portion.
            adjustment -= base_rate * fraction
            if key not in covered:
                adjustment += base_rate
        covered[key] = previous_fraction + fraction
    return paid_hours, unpaid_hours, leave_pay, adjustment


def period_amounts(entries, period_days, increment, rest_rates=(), *, leave_entries=(), pay_monthly_rest_days=False):
    """Aggregate roster snapshots. A daily or monthly base is earned once per date."""
    paid_dates = set()
    daily_dates = set()
    basic = piece = quantity = Decimal(0)
    hourly_pay_hours = Decimal(0)
    monthly_rates = sum(map(decimal, rest_rates), Decimal(0))
    units = set()
    basic_sources = []
    piece_sources = []
    for entry in entries:
        key = entry["date"], entry["basis"]
        base, amount = roster_parts(
            entry["type"], entry["basis"], entry["base_rate"], entry["default_rate"],
            entry["quantity"], entry["rate"], entry["attended"], entry["hours"],
        )
        if entry["attended"]:
            paid_dates.add(entry["date"])
        if entry["type"] in ("time", "hybrid"):
            basic_sources.append(entry["id"])
            if entry["basis"] == "hourly":
                basic += base
                if entry["attended"]:
                    hourly_pay_hours += decimal(entry["hours"])
            elif entry["attended"] and key not in daily_dates:
                daily_dates.add(key)
                if entry["basis"] == "monthly":
                    monthly_rates += decimal(entry["base_rate"])
                else:
                    basic += base
        if entry["type"] in ("piece", "hybrid"):
            piece_sources.append(entry["id"])
            piece += amount
            quantity += decimal(entry["quantity"])
            if entry["quantity"]:
                units.add(entry["unit"])
    if len(units) > 1:
        quantity = Decimal(0)
    paid_leave_hours, unpaid_leave_hours, leave_pay, leave_adjustment = leave_amounts(
        leave_entries, {entry["date"] for entry in entries}, daily_dates, period_days, pay_monthly_rest_days,
    )
    base_with_leave = max(Decimal(0), basic + monthly_day(monthly_rates, period_days) + leave_adjustment)
    rounded_leave_pay = money(leave_pay, increment)
    return {
        "days": len(paid_dates),
        "hourly_pay_hours": hourly_pay_hours,
        "rest_days": len(rest_rates),
        "basic": money(base_with_leave + leave_pay, increment) - rounded_leave_pay,
        "leave_pay": rounded_leave_pay,
        "paid_leave_hours": paid_leave_hours,
        "unpaid_leave_hours": unpaid_leave_hours,
        "piece": money(piece, increment),
        "quantity": quantity,
        "rate": piece / quantity if quantity else Decimal(0),
        "basic_sources": basic_sources,
        "piece_sources": piece_sources,
    }
