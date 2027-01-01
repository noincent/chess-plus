"""Check complete, unfiltered monthly reports against operator-supplied figures.

The operator, never the caller, supplies reference rows and a total. A check
describes this result only. It cannot certify a parser, model or data source.
"""

import math
from dataclasses import dataclass
from datetime import date

from .calendar import shift_month
from .types import Plan


@dataclass(frozen=True)
class Reference:
    month: date
    metric: str
    group: str
    unit: str
    total: float
    values: dict[str, float]

    @property
    def plan(self):
        return Plan(self.metric, self.group, self.month.strftime("%Y-%m"))

    def matches(self, report):
        total = report["total"]
        actual = {row["label"]: row["value"] for row in report["rows"]}
        return (
            total == self.total and self.unit == report["metric"]["unit"] and actual == self.values
        )


def amount(value):
    return type(value) in (int, float) and math.isfinite(value) and value == round(value, 2)


def references(items, metrics, dims, scope, visible):
    """Load only checks in the exact scope and visible metric set."""
    if not isinstance(items, list):
        raise ValueError("Use [[references]] tables")
    found = {}
    for item in items:
        fields = {"month", "metric", "group_by", "unit", "total", "values", "scope"}
        if not isinstance(item, dict) or set(item) != fields:
            raise ValueError(f"Each reference needs exactly {sorted(fields)}")
        metric, group, month = item["metric"], item["group_by"], item["month"]
        if (
            not isinstance(metric, str)
            or metric not in metrics
            or not isinstance(group, str)
            or group not in dims
            or type(month) is not date
            or month.day != 1
            or not 1900 <= month.year <= 9998
            or not isinstance(item["scope"], dict)
            or not item["scope"].keys() <= dims.keys()
            or not all(type(value) is str for value in item["scope"].values())
            or not isinstance(item["unit"], str)
            or not item["unit"].strip()
        ):
            raise ValueError("Invalid reference metric, dimension, month, scope or unit")
        values = item["values"]
        if not (
            amount(item["total"])
            and isinstance(values, dict)
            and 1 <= len(values) <= 200
            and all(k and k.strip() == k and amount(v) for k, v in values.items())
        ):
            raise ValueError(
                "Reference requires named rows and finite amounts with up to two decimals"
            )
        if item["scope"] != scope or metric not in visible:
            continue
        key = (metric, group, month.isoformat())
        if key in found:
            raise ValueError("Duplicate reference for this month and grouping")
        found[key] = Reference(month, metric, group, item["unit"], item["total"], values)
    return found


def check_result(ws, plan, report):
    """A badge requires full calendar windows and exactly matching semantics."""
    if not ws.references or plan.filters or plan.limit or not plan.group_by:
        return None

    def lookup(window):
        key = (plan.metric, plan.group_by, window["start"])
        ref = ws.references.get(key)
        if ref and shift_month(ref.month, 1).isoformat() == window["end"]:
            return ref

    current = lookup(report["period"])
    previous = lookup(report["comparison"]) if plan.compare else None
    if not current or (plan.compare and not previous):
        return None
    if previous:
        # Comparison SQL includes the union of groups from both months. A
        # group present in just one month contributes zero in the other.
        expected = set(current.values) | set(previous.values)
        actual = {row["label"]: (row["value"], row["previous"]) for row in report["rows"]}
        matched = (
            current.unit == previous.unit == report["metric"]["unit"]
            and current.total == report["total"]
            and previous.total == report["previous_total"]
            and actual
            == {k: (current.values.get(k, 0), previous.values.get(k, 0)) for k in expected}
        )
    else:
        matched = current.matches(report)
    return {
        "matched": matched,
        "name": "Monthly reference",
        "description": (
            "The unit, totals and every group match the profile’s reference figures."
            if matched
            else "The unit, totals or groups differ from the profile’s reference figures. Review the source and mapping."
        ),
    }
