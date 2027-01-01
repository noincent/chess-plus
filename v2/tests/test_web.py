"""Integration tests for workspaces, isolated conversation history and the HTTP boundary."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from chessplus.catalog import CatalogError
from chessplus.conversation import History, Reports, SessionExpired
from chessplus.demo import seed
from chessplus.language import parse
from chessplus.types import Plan
from chessplus.web import make_app


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(TemporaryDirectory()))
        cls.spaces = seed(root / "examples")

    def setUp(self):
        self.service = Reports(self.spaces, parse, demo=True)
        self.client = self.enterContext(
            TestClient(make_app(self.service), base_url="http://127.0.0.1")
        )

    def ask(self, question, session=None, workspace="studio"):
        response = self.client.post(
            "/api/query", json={"workspace": workspace, "question": question, "session": session}
        )
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_examples_and_suggested_follow_ups(self):
        response = self.client.get("/api/workspaces")
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertNotIn("sqlite", response.text)
        self.assertEqual(response.json()["planner"], "rules")
        for ws in response.json()["workspaces"]:
            for question in ws["examples"]:
                with self.subTest(question=question, workspace=ws["id"]):
                    start = self.ask(question, workspace=ws["id"])
                    self.assertEqual(start["status"], "ok")
                    for step in start["suggestions"]:
                        self.assertEqual(
                            self.ask(step, start["session"], ws["id"])["status"], "ok", step
                        )

    def test_readme_question_and_filters(self):
        for space, expected in [("studio", 1212.5), ("relay", 1258.75)]:
            result = self.ask("How many approved hours did we record last month?", workspace=space)
            self.assertEqual(result["total"], expected)
            self.assertEqual(result["plan"]["period"], "last_month")

    def test_branch_and_recover_from_clarification(self):
        parent = self.ask("Approved hours by project last month")["session"]
        design = self.ask("Only for Design", parent)
        retry = self.ask("Only for Finance", design["session"])
        self.assertEqual(retry["status"], "clarify")
        self.assertNotIn("sql", retry)
        self.assertEqual(retry["session"], design["session"])
        change = self.ask("Compare with the previous period", retry["session"])
        self.assertEqual((change["total"], change["previous_total"]), (286.25, 387.5))
        self.assertEqual(change["changes"], ["Compare: Off → On"])
        branch = self.ask("Break that down by team", parent)
        self.assertEqual(branch["total"], 1212.5)
        self.assertEqual(branch["filters"], [])
        self.assertIn(
            "Design down 101.25 hours",
            self.ask("Compare with the previous period", branch["session"])["movement"],
        )

    def test_template_rebinds_on_compatible_workspace_only(self):
        source = self.ask("Top 3 projects by billable hours last quarter")
        template = source["template"]
        self.assertEqual(set(template), {"format", "metric", "dimensions", "scope", "plan"})
        self.assertNotIn("time_entries", str(template))
        self.assertNotIn("Meridian", str(template))

        def post(data, workspace="relay"):
            return self.client.post("/api/run", json={"workspace": workspace, "template": data})

        response = post(template)
        self.assertEqual(response.status_code, 200)
        target = response.json()
        self.assertEqual(target["total"], 2970.25)
        self.assertEqual(target["planner"], "template")
        self.assertIn("seconds_spent", target["sql"])
        self.assertNotIn("minutes", target["sql"])
        self.assertEqual(
            self.ask(target["question"], workspace="relay")["trace_id"], target["trace_id"]
        )
        self.assertEqual(self.ask("Only for Design", target["session"], "relay")["status"], "ok")
        for incompatible in [
            {**template, "sql": "select 1"},
            {**template, "scope": {"team": "Design"}},
            {**template, "metric": {**template["metric"], "definition": "Includes pending"}},
            {**template, "plan": {**template["plan"], "limit": 500}},
            {**template, "plan": {**template["plan"], "filters": [["team", "Unknown"]]}},
        ]:
            self.assertEqual(post(incompatible).status_code, 422)
        self.assertEqual(post(template, "retail").status_code, 422)

    def test_untrusted_request_shapes(self):
        valid = {"workspace": "studio", "question": "Logged hours"}
        for extra in (
            {"scope": {}},
            {"sql": "select 1"},
            {"plan": {}},
            {"question": 2},
            {"question": " "},
            {"question": "a" * 501},
            {"database": "other.sqlite"},
        ):
            self.assertEqual(
                self.client.post("/api/query", json={**valid, **extra}).status_code, 422
            )
        for header, expected in [
            ({"Origin": "https://other.invalid"}, 403),
            ({"Host": "other.invalid"}, 400),
            ({"Content-Type": "text/plain"}, 415),
        ]:
            self.assertEqual(
                self.client.post("/api/query", json=valid, headers=header).status_code, expected
            )
        bad = {**valid, "workspace": "unknown"}
        self.assertEqual(self.client.post("/api/query", json=bad).status_code, 404)
        session = self.ask("Logged hours", workspace="relay")["session"]
        self.assertEqual(
            self.client.post("/api/query", json={**valid, "session": session}).status_code, 409
        )

    def test_failed_query_hides_source_details(self):
        with patch(
            "chessplus.conversation.run", side_effect=CatalogError("sensitive database path")
        ):
            response = self.client.post(
                "/api/query", json={"workspace": "studio", "question": "Logged hours"}
            )
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("sensitive", response.text)

    def test_concurrent_workspace_queries(self):
        def ask(ws):
            result = self.service.ask(ws, "Approved hours by project last month")
            return result["workspace"], result["total"]

        ids = ["studio", "relay"] * 4
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(ask, ids))
        self.assertEqual(results, [("studio", 1212.5), ("relay", 1258.75)] * 4)

    def test_history_expiration_and_eviction(self):
        h = History(capacity=1)
        old = h.save("studio", Plan("logged_hours"))
        latest = h.save("studio", Plan("billable_hours"))
        self.assertEqual(h.parent("studio", latest).metric, "billable_hours")
        with self.assertRaises(SessionExpired):
            h.parent("studio", old)
        h = History(ttl=0)
        with self.assertRaises(SessionExpired):
            h.parent("studio", h.save("studio", Plan("logged_hours")))
