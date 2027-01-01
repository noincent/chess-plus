"""Resolve relative dates against a workspace clock. End dates are exclusive."""

import re
from datetime import date, timedelta

from .types import Clarify

DAY = timedelta(days=1)


def shift_month(d: date, amount: int) -> date:
    year, month = divmod(d.year * 12 + d.month - 1 + amount, 12)
    return date(year, month + 1, 1)


def window(label, start, end):
    return {"label": label, "start": start.isoformat() if start else None, "end": end.isoformat()}


def periods(code: str, today: date, compare: bool):
    """Current partial periods compare the same elapsed days, capped at prior period end."""
    if code == "all":
        if compare:
            raise Clarify("Choose a week, month, quarter or year before comparing.")
        return window("All dates", None, today + DAY), None
    if code in {"this_week", "last_week"}:
        start = today - timedelta(days=today.weekday() + (7 if code == "last_week" else 0))
        prior, end = start - DAY * 7, start + DAY * 7

        def fmt(d):
            return f"Week of {d:%d %b %Y}"
    else:
        if re.fullmatch(
            r"(?:19\d\d|[2-9]\d{3})(?:-(?:0[1-9]|1[0-2]))?", code
        ) and not code.startswith("9999"):
            size = 1 if "-" in code else 12
            start = date(int(code[:4]), int(code[5:]) if size == 1 else 1, 1)
        elif re.fullmatch(r"(?:this|last)_(?:year|month|quarter)", code):
            size = {"year": 12, "quarter": 3, "month": 1}[code.split("_")[1]]
            start = shift_month(today, -((today.month - 1) % size))
            if code.startswith("last"):
                start = shift_month(start, -size)
        else:
            raise Clarify("Specify a calendar year, YYYY-MM, or a supported relative period.")
        prior, end = shift_month(start, -size), shift_month(start, size)

        def fmt(d):
            if size == 1:
                return d.strftime("%B %Y")
            if size == 3:
                return f"Q{(d.month - 1) // 3 + 1} {d.year}"
            return str(d.year)

    if start > today:
        raise Clarify(f"Choose a period on or before the reporting date ({today}).")
    stop = min(end, today + DAY)
    previous_end = start if stop == end else min(start, prior + (stop - start))

    def describe(d, until, full_end):
        return fmt(d) if until == full_end else f"{fmt(d)} through {until - DAY:%d %b}"

    current = window(describe(start, stop, end), start, stop)
    previous = (
        window(describe(prior, previous_end, start), prior, previous_end) if compare else None
    )
    return current, previous
