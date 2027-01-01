"""Move an analysis across compatible profiles without exporting any result rows."""

from dataclasses import asdict

from .engine import decode_plan, validate
from .types import Clarify


def template(ws, plan):
    """Business meaning travels with the plan. Physical bindings stay with the operator."""
    dimensions = set(dict(plan.filters)) | set(ws.scope)
    if plan.group_by:
        dimensions.add(plan.group_by)
    return {
        "format": "chessplus-template-1",
        "metric": ws.metric_info(plan.metric),
        "dimensions": {k: ws.dimensions[k].label for k in sorted(dimensions)},
        "scope": ws.scope,
        "plan": {**asdict(plan), "filters": [list(pair) for pair in plan.filters]},
    }


def bind(ws, data):
    if not isinstance(data, dict) or data.get("format") != "chessplus-template-1":
        raise Clarify("Select a CHESS+ report template.")
    plan = decode_plan(data.get("plan"))
    validate(ws, plan)
    if data != template(ws, plan):
        raise Clarify(
            "The metric definition, dimensions or scope differ. Review the target catalog."
        )
    return plan


def title(ws, plan):
    """Render an editable question without trusting a file's display text."""
    words = [ws.metrics[plan.metric].label]
    if plan.group_by:
        words.append("by " + ws.dimensions[plan.group_by].label.lower())
    if plan.limit:
        words.append(f"top {plan.limit}")
    for key, value in plan.filters:
        words.append(f"for {ws.dimensions[key].label.lower()} {value}")
    if plan.period != "all":
        words.append(plan.period.replace("_", " "))
    if plan.compare:
        words.append("compared with the previous period")
    return " ".join(words)
