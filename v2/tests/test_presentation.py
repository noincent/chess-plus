"""The same report can have several presentations but only one execution receipt."""

import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from chessplus.calendar import periods
from chessplus.conversation import Reports, next_steps
from chessplus.demo import seed
from chessplus.engine import replay
from chessplus.language import parse
from chessplus.lexicon import translate
from chessplus.presentation import period_name, workspace_info
from chessplus.web import make_app


class LocalizationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(TemporaryDirectory()))
        cls.spaces = seed(root / "demo")
        cls.studio = cls.spaces[0]
        reports = Reports(cls.spaces, parse, demo=True)
        cls.client = cls.enterClassContext(
            TestClient(make_app(reports), base_url="http://127.0.0.1")
        )

    def ask(self, lang, question, session=None):
        result = self.client.post(
            "/api/query",
            params={"lang": lang},
            json={"workspace": "studio", "question": question, "session": session},
        )
        self.assertEqual(result.status_code, 200)
        return result.json()

    def test_translations_never_enter_receipt_or_template(self):
        reports = []
        for lang in ["en", "ru", "zh"]:
            result = self.ask(lang, translate(self.studio.examples[0], lang))
            result = self.ask(lang, translate("Only for Design", lang), result["session"])
            result = self.ask(
                lang, translate("Compare with the previous period", lang), result["session"]
            )
            self.assertEqual(result["params"][-1], "Design")
            self.assertTrue(replay(self.studio, result)[0])
            self.assertEqual(result["total"], 286.25)
            self.assertEqual(result["previous_total"], 387.5)
            if lang != "en":
                localized = result["display"]
                self.assertNotIn("sql", localized)
                self.assertNotIn("session", localized)
                self.assertNotIn("Design", str(localized["filters"]))
                self.assertNotIn("Compare", str(localized["changes"]))
                self.assertNotIn("hours", localized["answer"])
            reports.append(result)
        for key in ("sql", "params", "trace_id", "plan", "template", "rows"):
            self.assertEqual(reports[0][key], reports[1][key])
            self.assertEqual(reports[1][key], reports[2][key])

    def test_rendering_and_request_language_are_independent(self):
        data = self.ask("ru", "按项目显示上个月已批准的工时")
        self.assertIn("Утверждённые", data["display"]["metric"]["label"])
        turn = self.ask("zh", "Разбей по командам", data["session"])
        self.assertEqual(turn["display"]["group_by"]["label"], "团队")
        self.assertTrue(turn["display"]["reference"]["matched"])
        self.assertNotIn("Monthly", turn["display"]["reference"]["name"])
        self.assertEqual(
            {r["label"] for r in turn["display"]["rows"]}, {"设计", "运营", "工程", "研究"}
        )
        self.assertEqual(self.client.get("/api/workspaces?lang=bad").status_code, 422)

    def test_ambiguity_never_executes_or_loses_a_constraint(self):
        for lang, q in [
            ("zh", "上个月设计团队按项目统计工时"),
            ("ru", "Часы по проектам для отдела дизайна за прошлый месяц"),
        ]:
            response = self.ask(lang, q)
            self.assertEqual(response["status"], "clarify")
            self.assertNotIn("sql", response)
            self.assertNotEqual(response["display"]["message"], response["message"])
            for question in response["display"]["suggestions"]:
                chosen = self.ask(lang, question)
                self.assertEqual(chosen["plan"]["filters"], [["team", "Design"]])

    def test_offered_suggestions_map_to_the_same_plan(self):
        for ws in self.spaces:
            for q in ws.examples:
                plan = parse(q, ws.vocab)
                for suggestion in next_steps(ws, plan):
                    expected = parse(suggestion, ws.vocab, plan)
                    for lang in ("ru", "zh"):
                        with self.subTest(workspace=ws.id, prompt=suggestion, lang=lang):
                            self.assertEqual(
                                parse(translate(suggestion, lang), ws.vocab, plan), expected
                            )

    def test_unknown_operator_names_are_preserved(self):
        self.assertIn("Design", workspace_info(self.studio, "ru", False)["dimensions"][1]["values"])
        self.assertIn("Дизайн", workspace_info(self.studio, "ru", True)["dimensions"][1]["values"])

    def test_partial_date_windows_show_exact_bounds(self):
        for lang, expected in [
            ("ru", "01.06.2026 – 18.06.2026"),
            ("zh", "2026/06/01 – 2026/06/18"),
        ]:
            current, previous = periods("this_month", date(2026, 6, 18), True)
            self.assertEqual(period_name(current, lang), expected)
            self.assertEqual(period_name(previous, lang), expected.replace("06", "05"))
