"""Hand-countable facts exercise the compiler independently of the planner."""

import json
import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from chessplus.calendar import periods
from chessplus.catalog import CatalogError, read_catalog, readonly
from chessplus.demo import SCHEMAS
from chessplus.engine import replay, run
from chessplus.types import Clarify, Plan

PROFILES = Path(__file__).parents[1] / "chessplus" / "profiles"
# Same activities in two incompatible exports. The late May row must not
# count toward a May 1–18 comparison. The future June row is invisible.
FACTS = [
    ("2026-05-01", "A", "Design", 90, True, True),
    ("2026-05-18", "Retired", "Design", 60, True, False),
    ("2026-05-19", "A", "Design", 500, True, True),
    ("2026-06-01", "A", "Design", 45, True, True),
    ("2026-06-11", "B", "Ops", 105, True, False),
    ("2026-06-18", "A", "Design", 15, True, False),
    ("2026-06-18", "B", "Ops", 45, False, True),
    ("2026-06-19", "B", "Ops", 600, True, True),
]


class Fixture(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def create(self, key="studio", facts=FACTS, settings="", nocase=False):
        config = self.root / f"{key}.toml"
        config.write_text(settings + (PROFILES / config.name).read_text())
        schema = SCHEMAS[key]
        if nocase:
            schema = schema.replace("team TEXT", "team TEXT COLLATE NOCASE")
        with closing(sqlite3.connect(config.with_suffix(".sqlite"))) as db, db:
            db.execute("CREATE TABLE " + schema)
            for day, project, team, minutes, signed, paid in facts:
                if key == "studio":
                    tail = (minutes, "approved" if signed else "pending", int(paid))
                else:
                    tail = (minutes * 60, int(signed), "client" if paid else "internal")
                db.execute(
                    f"INSERT INTO {schema.split('(')[0]} VALUES (?,?,?,?,?,?)",
                    (day, project, team, *tail),
                )
        return read_catalog(config)


class CompilerTests(Fixture):
    def test_same_facts_different_schema(self):
        studio, relay = self.create(), self.create("relay")
        for metric, expected in [
            ("approved_hours", 2.75),
            ("logged_hours", 3.5),
            ("billable_hours", 0.75),
        ]:
            with self.subTest(metric=metric):
                plan = Plan(metric, "project", "this_month", compare=True)
                a, b = run(studio, plan), run(relay, plan)
                self.assertNotEqual(a["sql"], b["sql"])
                self.assertEqual(a["rows"], b["rows"])
                self.assertEqual(a["total"], b["total"])
                self.assertEqual(a["total"], expected)
                self.assertEqual(a["previous_total"], b["previous_total"])

    def test_partial_month_and_disappearing_group(self):
        ws = self.create()
        result = run(ws, Plan("approved_hours", "project", "this_month", compare=True))
        self.assertEqual(
            result["rows"],
            [
                {"label": "B", "value": 1.75, "previous": 0},
                {"label": "A", "value": 1, "previous": 1.5},
                {"label": "Retired", "value": 0, "previous": 1},
            ],
        )
        self.assertEqual(result["previous_total"], 2.5)
        self.assertEqual(result["comparison"]["end"], "2026-05-19")
        self.assertEqual(result["period"]["end"], "2026-06-19")

    def test_limit_applies_after_totals_and_exported_sql_runs(self):
        ws = self.create()
        p = Plan("approved_hours", "project", "this_month", compare=True, limit=1)
        result = run(ws, p)
        self.assertTrue(result["limited"])
        self.assertEqual(result["rows"], [{"label": "B", "value": 1.75, "previous": 0}])
        self.assertEqual((result["total"], result["previous_total"]), (2.75, 2.5))
        with readonly(ws.database) as db:
            row = db.execute(result["sql"], result["params"]).fetchone()
        self.assertEqual(row["group_count"], 3)
        self.assertEqual(row["total_raw"], 165)
        self.assertEqual(row["label"], result["rows"][0]["label"])

    def test_total_computed_before_rounding(self):
        facts = [("2026-06-03", c, "Ops", 1, True, True) for c in "ABC"]
        result = run(self.create(facts=facts), Plan("logged_hours", "project"))
        self.assertEqual(result["total"], 0.05)
        self.assertEqual([r["value"] for r in result["rows"]], [0.02] * 3)
        self.assertEqual([r["label"] for r in result["rows"]], list("ABC"))

    def test_zero_is_distinct_from_empty(self):
        ws = self.create(facts=[("2026-06-03", "A", "Ops", 0, True, True)])
        zero = run(ws, Plan("approved_hours"))
        empty = run(ws, Plan("approved_hours", period="last_month"))
        self.assertEqual(zero["rows"], [{"label": "Total", "value": 0, "previous": None}])
        self.assertEqual(empty["rows"], [])
        self.assertIn("No matching", empty["answer"])

    def test_filter_is_bound_verbatim(self):
        project = "O'Connor & Co."
        ws = self.create(facts=[("2026-06-03", project, "Ops", 30, True, True)])
        result = run(ws, Plan("logged_hours", filters=(("project", project),)))
        self.assertNotIn(project, result["sql"])
        self.assertIn(project, result["params"])
        self.assertEqual(result["total"], 0.5)

    def test_replay_checks_contents_and_recompiles(self):
        ws = self.create()
        result = run(ws, Plan("approved_hours", "project", "this_month", (("team", "Design"),)))
        original = json.loads(json.dumps(result))
        original["total"] = 1  # JavaScript numeric round-trip
        self.assertTrue(replay(ws, original)[0])
        for field, edited in (
            ("sql", "not SQL"),
            ("params", []),
            ("total", 99),
            ("filters", []),
            ("rows", []),
        ):
            with self.subTest(field=field):
                matches, current = replay(ws, {**original, field: edited})
                self.assertFalse(matches)
                self.assertEqual(current["total"], 1)
        later = replace(ws, as_of=date(2026, 6, 20))
        self.assertFalse(replay(later, original)[0])
        with self.assertRaises(Clarify):
            replay(ws, {**original, "workspace": "other"})
        with self.assertRaises(Clarify):
            replay(ws, {**original, "plan": {"sql": "not a plan"}})
        with closing(sqlite3.connect(ws.database)) as db, db:
            db.execute(
                "INSERT INTO time_entries VALUES ('2026-06-05','A','Design',30,'approved',1)"
            )
        self.assertFalse(replay(ws, original)[0])

    def test_invalid_plans_rejected_before_sql(self):
        ws = self.create()
        base = Plan("approved_hours", "project", "last_month")
        for patch in [
            {"metric": "margin"},
            {"group_by": "staff"},
            {"period": "all", "compare": True},
            {"limit": True},
            {"limit": 51},
            {"limit": 2, "group_by": None},
            {"compare": "true"},
            {"filters": (("team", "Finance"),)},
            {"filters": (("team", "Ops"), ("team", "Design"))},
        ]:
            with self.subTest(patch=patch), self.assertRaises(Clarify):
                run(ws, replace(base, **patch))


class CatalogTests(Fixture):
    def test_workspace_restrictions_are_additive(self):
        ws = self.create(settings='scope = {team="Design"}\nvisible_metrics=["approved_hours"]\n')
        self.assertEqual(ws.vocab.values["team"], ("Design",))
        self.assertEqual(set(ws.metrics), {"approved_hours"})
        self.assertNotIn("Ops", repr(ws.info()))
        report = run(ws, Plan("approved_hours", "team", "this_month"))
        self.assertEqual(report["total"], 1)
        self.assertIn("Design", report["params"])
        with self.assertRaises(Clarify):
            run(ws, Plan("approved_hours", filters=(("team", "Ops"),)))
        with self.assertRaises(Clarify):
            run(ws, Plan("logged_hours"))

    def test_scope_overrides_default_collation_and_future_values_are_hidden(self):
        facts = [
            ("2026-05-01", "A", "Design", 60, True, True),
            ("2026-05-01", "B", "DESIGN", 120, True, True),
            ("2026-06-19", "C", "Design", 240, True, True),
        ]
        ws = self.create(facts=facts, settings='scope = {team="Design"}\n', nocase=True)
        self.assertEqual(ws.vocab.values["project"], ("A",))
        self.assertEqual(run(ws, Plan("logged_hours"))["total"], 1)

    def test_recheck_source_after_startup(self):
        ws = self.create()
        for project, minutes in [("New", 60), ("A", "bad")]:
            with closing(sqlite3.connect(ws.database)) as db, db:
                db.execute(
                    "INSERT INTO time_entries VALUES ('2026-06-01',?,'Design',?,'approved',1)",
                    (project, minutes),
                )
            with self.assertRaisesRegex(
                CatalogError, "Dimension values" if minutes == 60 else "numeric"
            ):
                run(ws, Plan("approved_hours"))

    def test_readonly_connection(self):
        ws = self.create()
        with readonly(ws.database) as db:
            self.assertEqual(db.execute("PRAGMA query_only").fetchone()[0], 1)
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("CREATE TABLE unexpected(i)")

    def test_mistyped_profile_never_creates_a_database(self):
        source = (PROFILES / "studio.toml").read_text()
        config = self.root / "bad.toml"
        config.write_text(source)
        with self.assertRaises(CatalogError):
            read_catalog(config)
        self.assertFalse((self.root / "studio.sqlite").exists())
        self.create()
        for old, new in [
            ("work_date", "missing"),
            ("time_entries", "time_entries AS t"),
            ("divisor = 60", "divisor = 0"),
            ("as_of =", "typo ="),
            ("team]", "project2]"),
        ]:
            with self.subTest(new=new):
                if new == "project2]":
                    config.write_text('scope = {team="Design"}\n' + source.replace(old, new))
                else:
                    config.write_text(source.replace(old, new))
                with self.assertRaises(CatalogError):
                    read_catalog(config)

    def test_bad_dates_and_amounts_fail_loudly(self):
        for day, minutes, key in [("2026-02-30", 60, "relay"), ("2026-05-10", "unknown", "studio")]:
            with self.subTest(key=key), self.assertRaises(CatalogError):
                self.create(key, facts=[(day, "A", "Design", minutes, True, True)])

    def test_high_cardinality_dimension(self):
        facts = [("2026-05-10", f"P{n}", "Design", 60, True, True) for n in range(201)]
        with self.assertRaisesRegex(CatalogError, "200"):
            self.create(facts=facts)


class CalendarTests(unittest.TestCase):
    def test_boundaries(self):
        for today, period, current, prior, until in [
            (date(2024, 3, 1), "last_month", "2024-02-01", "2024-01-01", "2024-02-01"),
            (date(2024, 3, 30), "this_month", "2024-03-01", "2024-02-01", "2024-03-01"),
            (date(2026, 1, 1), "last_quarter", "2025-10-01", "2025-07-01", "2025-10-01"),
            (date(2026, 1, 1), "this_week", "2025-12-29", "2025-12-22", "2025-12-26"),
            (date(2026, 1, 1), "2025", "2025-01-01", "2024-01-01", "2025-01-01"),
        ]:
            with self.subTest(today=today, period=period):
                a, b = periods(period, today, True)
                self.assertEqual((a["start"], b["start"], b["end"]), (current, prior, until))
        with self.assertRaises(Clarify):
            periods("2030", date(2026, 1, 1), False)
