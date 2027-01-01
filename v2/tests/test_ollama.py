"""A mocked transport exercises the local planner without Ollama installed."""

import json
import unittest
from http.client import HTTPException
from unittest.mock import patch

from chessplus.ollama import OllamaPlanner, PlannerFailure
from chessplus.types import Clarify, Plan, Vocabulary


class OllamaTests(unittest.TestCase):
    def setUp(self):
        self.http = self.enterContext(patch("chessplus.ollama.HTTPConnection"))
        self.connection = self.http.return_value
        self.response = self.connection.getresponse.return_value
        self.response.status = 200
        self.vocab = Vocabulary(
            metrics={"approved": ("approved hours",), "billed": ("billable hours",)},
            dimensions={"project": ("client project",), "team": ("team",)},
            values={"team": ("Support",), "project": ("Delta", "Bravo")},
            ambiguous={"hours": ("approved", "billed")},
            labels={"approved": "Approved hours", "billed": "Billable hours"},
        )
        self.planner = OllamaPlanner("local-model:3b")
        self.plan = {
            "metric": "approved",
            "group_by": "project",
            "period": "last_month",
            "filters": {"team": "Support"},
            "compare": False,
            "limit": None,
        }

    def answer(self, content):
        self.response.read.return_value = json.dumps(
            {
                "done": True,
                "message": {"role": "assistant", "content": content},
            }
        ).encode()

    def test_structured_follow_up_and_only_logical_context(self):
        self.answer(json.dumps({"plan": self.plan}))
        previous = Plan("approved", period="last_month", filters=(("team", "Support"),))
        result = self.planner("Split by project", self.vocab, previous)
        self.assertEqual(Plan("approved", "project", "last_month", (("team", "Support"),)), result)
        self.http.assert_called_once_with("127.0.0.1", 11434, timeout=30)
        args, kwargs = self.connection.request.call_args
        self.assertEqual(("POST", "/api/chat"), args)
        payload = json.loads(kwargs["body"])
        self.assertIs(payload["stream"], False)
        fields = payload["format"]["properties"]["plan"]["anyOf"][0]["properties"]
        self.assertEqual(fields["metric"]["enum"], ["approved", "billed"])
        self.assertEqual(fields["filters"]["properties"]["team"]["enum"], ["Support"])
        context = json.loads(payload["messages"][1]["content"])
        self.assertEqual(
            set(context),
            {
                "metrics",
                "dimensions",
                "ambiguous",
                "labels",
                "previous",
                "question",
            },
        )
        self.assertEqual(context["question"], "Split by project")
        self.assertEqual(context["previous"]["filters"], {"team": "Support"})
        self.connection.close.assert_called_once()

    def test_named_and_calendar_periods(self):
        for period in ("2024", "2025-01", "last_week", "this_year", "last_quarter"):
            with self.subTest(period=period):
                plan = dict(self.plan, period=period, compare=True, limit=50)
                self.answer(json.dumps({"plan": plan}))
                result = self.planner("Compare approved hours", self.vocab)
                self.assertEqual((result.period, result.limit, result.compare), (period, 50, True))

    def test_filter_case_maps_to_visible_value_only(self):
        self.answer(json.dumps({"plan": dict(self.plan, filters={"team": "support"})}))
        result = self.planner("Support projects", self.vocab)
        self.assertEqual((("team", "Support"),), result.filters)
        self.vocab.values["team"] = ("Support", "SUPPORT")
        with self.assertRaises(PlannerFailure):
            self.planner("Support projects", self.vocab)

    def test_invalid_fields_cannot_be_silently_ignored(self):
        changes = [
            {"metric": "unknown"},
            {"group_by": "employee"},
            {"group_by": []},
            {"sql": "model output"},
            {"filters": []},
            {"filters": {"unknown": "Support"}},
            {"filters": {"team": "Delta"}},
            {"filters": {"team": ["Support"]}},
            {"compare": 1},
            {"compare": True, "period": "all"},
            {"period": 1},
            *({"limit": x} for x in [True, False, -1, 0, 51, 2.5, "2"]),
            *({"period": x} for x in ["yesterday", "2025-00", "2025-13", "1899", "9999-09"]),
        ]
        for change in changes:
            with self.subTest(change=change):
                self.answer(json.dumps({"plan": self.plan | change}))
                with self.assertRaises(PlannerFailure):
                    self.planner("Show approved hours", self.vocab)

    def test_reject_duplicate_keys_truncated_and_unexpected_shapes(self):
        duplicate = json.dumps({"plan": self.plan}).replace(
            '"team": "Support"', '"team": "Other", "team": "Support"'
        )
        for text in (duplicate, "[]", "{}", '{"plan":{}}', '{"plan":null,"sql":"raw"}', "raw"):
            with self.subTest(text=text):
                self.answer(text)
                with self.assertRaises(PlannerFailure) as caught:
                    self.planner("Show approved hours", self.vocab)
                self.assertIn("invalid plan", str(caught.exception))

    def test_clarification_without_untrusted_text(self):
        self.answer('{"plan": null}')
        with self.assertRaisesRegex(Clarify, "specify one metric") as caught:
            self.planner("Show hours", self.vocab)
        self.assertNotIsInstance(caught.exception, PlannerFailure)

    def test_oversize_and_malformed_replies(self):
        for body in (
            b"a" * 65537,
            b"[]",
            b"\xff",
            b'{"done":false}',
            b'{"error":"raw"}',
            b'{"done":true,"message":{"role":"assistant","content":{}}}',
        ):
            self.response.read.return_value = body
            with self.assertRaises(PlannerFailure) as caught:
                self.planner("Show hours", self.vocab)
            self.assertNotIn("raw", str(caught.exception))
        self.response.read.assert_called_with(65537)

    def test_redirect_never_followed(self):
        self.response.status = 307
        with self.assertRaises(PlannerFailure):
            self.planner("Show hours", self.vocab)
        self.http.assert_called_once()
        self.connection.request.assert_called_once()
        self.response.read.assert_not_called()

    def test_transport_failure_is_redacted_and_closed(self):
        for error in (TimeoutError, HTTPException):
            self.connection.request.side_effect = error("sensitive diagnostic")
            with self.assertRaises(PlannerFailure) as caught:
                self.planner("Show hours", self.vocab)
            self.assertNotIn("sensitive", str(caught.exception))
        self.assertEqual(2, self.connection.close.call_count)

    def test_cloud_model_tags_refused_before_request(self):
        for name in ("", "model-cloud", "model:cloud", "model:7b-cloud", "two words"):
            with self.assertRaises(ValueError):
                OllamaPlanner(name)
        self.http.assert_not_called()
