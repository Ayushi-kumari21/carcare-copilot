"""The car-health rules: how urgent each service item is, and the safety lock.

Nothing here is stored. Everything is calculated from:
  * the service catalog (intervals, safety flag, wear rules)
  * this car's readings (last done, measured pad thickness, ...)
  * the current mileage and the demo clock ("today")
So when Simulate Time moves the clock and mileage, urgency changes by itself.

Urgency bands (from the pitch deck):
  due in <= 1 day   -> critical
  due in 2-7 days   -> high
  due in 8-30 days  -> medium
  due in 30+ days   -> low ("safe to wait")
Honesty rules:
  * a SAFETY item due within 7 days is always critical
  * a NON-safety item never goes above "high", even when overdue
Safety floor:
  * a safety item due within 30 days is LOCKED: it can never be deferred
"""
from dataclasses import dataclass
from datetime import date, timedelta

URGENCY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
LOCK_WINDOW_DAYS = 30


@dataclass
class Due:
    miles_left: int | None      # negative = overdue by that many miles
    days_left: int | None       # negative = overdue by that many days
    by_date: bool               # True when the date limit comes before the mileage limit


def miles_left(item, odometer: int) -> float | None:
    """Miles until this item is due (negative if overdue), or None if unknown."""
    # Wear-based (brake pads): how much is left above the limit, at the wear rate.
    if item["wear_per_1000mi"] and item["measured_value"] is not None:
        spare = item["measured_value"] - item["wear_min_safe"]
        miles_at_check = spare / item["wear_per_1000mi"] * 1000
        driven_since = odometer - (item["measured_at_mi"] or odometer)
        return round(miles_at_check - driven_since)
    # Interval-based (oil every 7,500 miles).
    if item["interval_mi"] and item["last_done_mi"] is not None:
        return item["last_done_mi"] + item["interval_mi"] - odometer
    return None


def due(item, odometer: int, miles_per_day: float, today: date) -> Due:
    miles = miles_left(item, odometer)
    by_miles = int(miles // miles_per_day) if miles is not None and miles_per_day else None
    by_date = None
    if item["interval_days"] and item["last_done_date"]:
        due_on = date.fromisoformat(item["last_done_date"]) + timedelta(days=item["interval_days"])
        by_date = (due_on - today).days
    candidates = [d for d in (by_miles, by_date) if d is not None]
    days = min(candidates) if candidates else None
    return Due(
        miles_left=int(miles) if miles is not None else None,
        days_left=days,
        by_date=by_date is not None and (by_miles is None or by_date < by_miles),
    )


def urgency(days_left: int | None, is_safety: bool) -> str:
    if days_left is None:
        return "low"
    if days_left <= 1:
        level = "critical"
    elif days_left <= 7:
        level = "high"
    elif days_left <= 30:
        level = "medium"
    else:
        level = "low"
    if is_safety and days_left <= 7:
        level = "critical"
    if not is_safety and level == "critical":
        level = "high"
    return level


def is_locked(days_left: int | None, is_safety: bool) -> bool:
    return bool(is_safety) and days_left is not None and days_left <= LOCK_WINDOW_DAYS


def _span(days: int) -> str:
    """'about 5 days' / 'about 3 weeks' / 'about 4 months'."""
    days = abs(days)
    if days <= 1:
        return "about a day"
    if days < 14:
        return f"about {days} days"
    if days < 60:
        return f"about {round(days / 7)} weeks"
    months = round(days / 30)
    return f"about {months} month{'s' if months != 1 else ''}"


def due_text(d: Due) -> str:
    if d.days_left is None:
        return "No schedule on file."
    if d.by_date or d.miles_left is None:
        if d.days_left < 0:
            return f"Overdue by {_span(d.days_left)}."
        return f"Due in {_span(d.days_left)}."
    if d.miles_left < 0:
        return f"Overdue by {abs(d.miles_left):,} miles."
    return f"About {d.miles_left:,} miles left ({_span(d.days_left)})."


def advice(level: str, locked: bool, days_left: int | None) -> str:
    if locked:
        return "Replace now. This affects your safety, so we won't suggest waiting."
    if level in ("critical", "high"):
        return "Do this soon, ideally this week."
    if level == "medium":
        return "Plan this in the next few weeks."
    if days_left is not None and days_left > 180:
        return f"In good shape. Next check in {_span(days_left)}."
    if days_left is None:
        return "Nothing to do right now."
    return f"Safe to wait {_span(days_left)}. We'll remind you."


# How long each job takes at the shop, in minutes (shown on the booking page and in "Not now").
JOB_MINUTES = {"brakes": 90, "oil": 30, "tires": 20, "cabin": 15, "battery": 30,
               "alignment": 60, "coolant": 60, "spark_plugs": 90}
