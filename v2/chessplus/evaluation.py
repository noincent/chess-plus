"""Run a fixed synthetic regression suite. Score the final answer in each conversation.

The reference values in cases.json came from direct SQLite queries against the
seeded fixtures (as of 2026-06-18), independent of the planner and SQL compiler.
For example, to check studio-approval, run this against studio.sqlite:

    SELECT project, SUM(minutes) / 60.0 FROM time_entries
    WHERE status = 'approved' AND work_date LIKE '2026-05-%'
    GROUP BY project ORDER BY 2 DESC, 1 ASC

Relay uses SUM(seconds_spent) / 3600.0 and signed_off = 1 for approval.
Billable hours also require chargeable = 1 (Studio) or rate_type = 'client'
(Relay). Retail uses COUNT(*) for orders, SUM(refunded_cents) / 100.0 for
refunds and SUM(amount_cents - refunded_cents) / 100.0 for net sales.

Totals include all groups before ranking. Comparison rows pair results from
separate queries for May vs April or June 1–18 vs May 1–18. Each row stores
[label, value] with the prior value appended for comparisons. The five
clarifications cover ambiguous terms and unavailable metrics, groups or values.
These authored cases cannot estimate accuracy on unseen questions.
"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .catalog import Workspace
from .demo import seed
from .engine import run
from .ollama import PlannerFailure
from .types import Clarify, Plan


def _answer(report: dict) -> dict:
    keys = ("label", "value")
    answer = {
        "metric": report["metric"]["key"],
        "unit": report["metric"]["unit"],
        "total": report["total"],
    }
    if report["limited"]:
        answer["limited"] = True
    if report["previous_total"] is not None:
        answer["previous_total"] = report["previous_total"]
        keys += ("previous",)
    answer["rows"] = [[row[k] for k in keys] for row in report["rows"]]
    return answer


def _predict(planner, workspace: Workspace, questions: list[str]) -> dict | str:
    previous = None
    for turn, question in enumerate(questions, 1):
        try:
            plan = planner(question, workspace.vocab, previous)
        except PlannerFailure:
            return "planner_failure"
        except Clarify:
            return "clarify" if turn == len(questions) else "early_clarification"
        if not isinstance(plan, Plan):
            return "invalid_plan"
        try:
            report = run(workspace, plan)
        except Clarify:
            return "invalid_plan"
        previous = plan
    return _answer(report)


def evaluate(planner) -> dict:
    """Evaluate on fresh demo data only. An invalid plan never earns clarification credit."""
    cases = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
    failures = []
    by_kind = {}
    with TemporaryDirectory() as folder:
        workspaces = {ws.id: ws for ws in seed(Path(folder) / "demo")}
        for case in cases:
            questions = case["questions"]
            kind = "follow_up" if len(questions) > 1 else "single"
            if case["expected"] == "clarify":
                kind = "clarify"
            counts = by_kind.setdefault(kind, {"passed": 0, "total": 0})
            counts["total"] += 1
            actual = _predict(planner, workspaces[case["workspace"]], questions)
            if actual == case["expected"]:
                counts["passed"] += 1
            else:
                failures.append({**case, "actual": actual})
    return {
        "passed": len(cases) - len(failures),
        "total": len(cases),
        "by_kind": by_kind,
        "failures": failures,
    }
