"""Validate a logical plan, bind values, run once, and issue a reproducible receipt."""

import hashlib
import json
import math
from dataclasses import asdict, fields
from decimal import ROUND_HALF_UP, Decimal

from .calendar import periods
from .catalog import CatalogError, Workspace, ident, inspect_source, readonly
from .references import check_result
from .types import Clarify, Plan


def decode_plan(obj) -> Plan:
    if not isinstance(obj, dict) or set(obj) != {f.name for f in fields(Plan)}:
        raise Clarify("Invalid receipt plan.")
    pairs = obj["filters"]
    if not isinstance(pairs, (list, tuple)) or not all(
        isinstance(row, (list, tuple)) and len(row) == 2 and all(type(v) is str for v in row)
        for row in pairs
    ):
        raise Clarify("Invalid receipt filters.")
    return Plan(**{**obj, "filters": tuple(tuple(row) for row in pairs)})


def validate(ws: Workspace, plan: Plan):
    p = decode_plan(asdict(plan))
    if type(p.metric) is not str or p.metric not in ws.metrics:
        raise Clarify("Choose an available metric.")
    if p.group_by is not None and (type(p.group_by) is not str or p.group_by not in ws.dimensions):
        raise Clarify("Choose an available grouping.")
    if type(p.period) is not str or type(p.compare) is not bool:
        raise Clarify("Invalid reporting period.")
    if p.limit is not None and (
        type(p.limit) is not int or not 1 <= p.limit <= 50 or not p.group_by
    ):
        raise Clarify("Rank between 1 and 50 groups and specify a dimension.")
    if len(dict(p.filters)) != len(p.filters):
        raise Clarify("Use a single value for each filter.")
    for k, v in p.filters:
        if k not in ws.dimensions or v not in ws.vocab.values[k]:
            raise Clarify("That filter is unavailable in the current workspace.")
    return periods(p.period, ws.as_of, p.compare)


def compile_report(ws: Workspace, plan: Plan):
    current, previous = validate(ws, plan)
    metric = ws.metrics[plan.metric]
    value, divisor = metric.measure(), metric.divisor
    group = (
        ident(ws.dimensions[plan.group_by].column) + " COLLATE BINARY"
        if plan.group_by
        else "'Total'"
    )
    day = ident(ws.day)
    params = []
    where = []
    if previous:
        measures = (
            f"SUM(CASE WHEN {day} >= ? THEN {value} ELSE 0 END) AS current_raw,\n"
            f"       SUM(CASE WHEN {day} < ? THEN {value} ELSE 0 END) AS previous_raw"
        )
        params.extend([current["start"], current["start"]])
    else:
        measures = f"SUM({value}) AS current_raw,\n       NULL AS previous_raw"
    start = (previous or current)["start"]
    if start:
        where.append(f"{day} >= ?")
        params.append(start)
    where.append(f"{day} < ?")
    params.append(current["end"])
    if previous and previous["end"] < current["start"]:
        # Exclude the unused tail of the prior calendar period in to-date comparisons.
        where.append(f"({day} < ? OR {day} >= ?)")
        params.extend([previous["end"], current["start"]])
    # Mandatory scope is independent of (and additive to) conversational filters.
    restrictions = [(ws.dimensions[k].column, v) for k, v in ws.scope.items()]
    restrictions += list(metric.where.items())
    restrictions += [(ws.dimensions[k].column, v) for k, v in plan.filters]
    for key, val in restrictions:
        where.append(f"{ident(key)} COLLATE BINARY = ?")
        params.append(val)

    conditions = "\n    AND ".join(where)
    # Return integer base units alongside the human units for exact cross-group totals.
    sql = f"""WITH grouped AS (
  SELECT {group} AS label,
       {measures}
  FROM main.{ident(ws.table)}
  WHERE {conditions}
  GROUP BY 1
)
SELECT label, current_raw / {divisor}.0 AS value, previous_raw / {divisor}.0 AS previous,
       SUM(current_raw) OVER () AS total_raw,
       SUM(previous_raw) OVER () AS previous_total_raw,
       COUNT(*) OVER () AS group_count
FROM grouped
ORDER BY current_raw DESC, label ASC"""
    if plan.limit:
        sql += "\nLIMIT ?"
        params.append(plan.limit)
    return sql, params, current, previous


def rounded(number):
    if not math.isfinite(number):
        raise CatalogError("Invalid numeric result")
    return float(Decimal(str(number)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def display(value, unit):
    amount = f"{value:,.2f}"
    return f"${amount}" if unit == "USD" else f"{amount.rstrip('0').rstrip('.')} {unit}"


def digest(report):
    # Stable across sessions. Hash the replayable facts, excluding prose and chat state.
    keys = (
        "version",
        "workspace",
        "as_of",
        "metric",
        "group_by",
        "period",
        "comparison",
        "scope",
        "filters",
        "plan",
        "sql",
        "params",
        "rows",
        "total",
        "previous_total",
        "limited",
    )

    def canonical(value):
        # Browser JSON exports round-trip 4.0 as 4.
        if type(value) is float and value.is_integer():
            return int(value)
        if isinstance(value, dict):
            return {k: canonical(v) for k, v in value.items()}
        if isinstance(value, (tuple, list)):
            return [canonical(v) for v in value]
        return value

    payload = json.dumps(
        canonical({key: report[key] for key in keys}), sort_keys=True, allow_nan=False
    )
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def largest_change(rows):
    def difference(row):
        return Decimal(str(row["value"])) - Decimal(str(row["previous"]))

    biggest = max(rows, key=lambda r: abs(difference(r)))
    return biggest, difference(biggest)


def run(ws: Workspace, plan: Plan):
    sql, params, period, comparison = compile_report(ws, plan)
    with readonly(ws.database) as conn:
        visible = inspect_source(
            conn, ws.table, ws.day, ws.dimensions, ws.metrics, ws.scope, ws.as_of
        )
        if visible != ws.vocab.values:
            raise CatalogError("Dimension values changed. Reload the reporting profile.")
        result = conn.execute(sql, params).fetchmany(201)
    if len(result) > 200:
        raise CatalogError("Too many groups. Check the reporting profile.")
    rows = [
        {
            "label": r["label"],
            "value": rounded(r["value"]),
            "previous": rounded(r["previous"]) if comparison else None,
        }
        for r in result
    ]
    m = ws.metrics[plan.metric]
    total = rounded(result[0]["total_raw"] / m.divisor) if rows else 0.0
    previous = None
    if comparison:
        previous = rounded(result[0]["previous_total_raw"] / m.divisor) if rows else 0.0
    grouping = (
        {"key": plan.group_by, "label": ws.dimensions[plan.group_by].label}
        if plan.group_by
        else None
    )
    filters = [{"label": ws.dimensions[k].label, "value": v} for k, v in plan.filters]
    limited = bool(rows and result[0]["group_count"] > len(rows))
    if not rows:
        answer = "No matching records for this selection."
    else:
        answer = f"{m.label} · {period['label']} — {display(total, m.unit)}"
        if previous is not None:
            answer += f" vs {display(previous, m.unit)} in {comparison['label']}"
        if limited:
            answer += f". Showing {len(rows)} of {result[0]['group_count']} groups. Total includes all groups."
    movement = ""
    if comparison and grouping and rows and not limited:
        # Describe the largest observed difference, without attributing a cause.
        biggest, delta = largest_change(rows)
        if delta:
            direction = "up" if delta > 0 else "down"
            movement = f"Largest change by {grouping['label'].lower()} · {biggest['label']} {direction} {display(abs(delta), m.unit)}"
            answer += "\n" + movement
    report = {
        "movement": movement,
        "status": "ok",
        "version": 1,
        "workspace": ws.id,
        "as_of": ws.as_of.isoformat(),
        "metric": ws.metric_info(plan.metric),
        "group_by": grouping,
        "plan": asdict(plan),
        "period": period,
        "comparison": comparison,
        "filters": filters,
        "scope": ws.scope_label,
        "rows": rows,
        "total": total,
        "previous_total": previous,
        "limited": limited,
        "sql": sql,
        "params": params,
        "answer": answer,
    }
    report["reference"] = check_result(ws, plan, report)
    report["trace_id"] = digest(report)
    return report


def replay(ws, saved):
    """Never run SQL or reuse bindings in an exported JSON document."""
    if not isinstance(saved, dict) or saved.get("workspace") != ws.id or saved.get("version") != 1:
        raise Clarify("Choose the workspace that issued this version 1 receipt.")
    current = run(ws, decode_plan(saved.get("plan")))
    try:
        matches = digest(saved) == saved.get("trace_id") == current["trace_id"]
    except (KeyError, TypeError, ValueError):
        matches = False
    return matches, current
