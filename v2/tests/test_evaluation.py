import json
import unittest
from unittest.mock import patch

from chessplus.engine import run
from chessplus.evaluation import evaluate
from chessplus.language import parse
from chessplus.ollama import PlannerFailure
from chessplus.types import Clarify, Plan


class EvaluationTests(unittest.TestCase):
    def test_rules_match_reference_results(self):
        result = evaluate(parse)
        self.assertEqual(result["failures"], [])
        self.assertEqual((result["passed"], result["total"]), (24, 24))
        self.assertEqual(result["by_kind"]["follow_up"], {"passed": 5, "total": 5})
        self.assertEqual(result, json.loads(json.dumps(result, allow_nan=False)))

    def test_refusing_everything_only_passes_clarification_cases(self):
        def refuse(*args):
            raise Clarify("More detail needed")

        result = evaluate(refuse)
        self.assertEqual(result["passed"], 5)
        self.assertEqual(result["by_kind"]["clarify"]["passed"], 5)
        self.assertEqual(result["by_kind"]["follow_up"]["passed"], 0)
        self.assertEqual(len(result["failures"]), 19)

    def test_invalid_plans_and_model_failure_never_score(self):
        def fail(*args):
            raise PlannerFailure("provider diagnostics")

        for planner, reason in (
            (fail, "planner_failure"),
            (lambda *args: Plan("unavailable"), "invalid_plan"),
        ):
            with self.subTest(reason=reason):
                result = evaluate(planner)
                self.assertEqual(result["passed"], 0)
                self.assertEqual({case["actual"] for case in result["failures"]}, {reason})
                self.assertNotIn("provider diagnostics", json.dumps(result))

    def test_same_total_does_not_hide_wrong_groups_units_or_comparison(self):
        def regress(workspace, plan):
            report = run(workspace, plan)
            if workspace.id == "studio" and plan.limit:
                report["rows"].reverse()
            if workspace.id == "relay" and plan.compare:
                report["rows"][0]["previous"] += 1
            if workspace.id == "retail" and plan.metric == "returns":
                report["metric"]["unit"] = "cents"
            return report

        with patch("chessplus.evaluation.run", side_effect=regress):
            result = evaluate(parse)
        self.assertEqual(
            [case["id"] for case in result["failures"]],
            ["studio-leaders", "relay-partial", "retail-refunds"],
        )
        for case in result["failures"]:
            self.assertEqual(case["actual"]["total"], case["expected"]["total"])
