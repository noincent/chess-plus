"""Reference checks must decline to endorse partial or differently scoped results."""

import sqlite3
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from chessplus.catalog import read_catalog
from chessplus.demo import seed
from chessplus.engine import run
from chessplus.types import Plan


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())) / "demo"
        self.ws, self.relay, self.retail = seed(self.root)
        self.plan = Plan("approved_hours", "team", "last_month")

    def test_all_demo_references_and_comparisons(self):
        for ws in (self.ws, self.relay, self.retail):
            for ref in ws.references.values():
                with self.subTest(ref=ref):
                    self.assertTrue(run(ws, ref.plan)["reference"]["matched"])
                    if ref.month.month == 5:
                        report = run(ws, replace(ref.plan, compare=True))
                        self.assertTrue(report["reference"]["matched"])

    def test_changed_group_detected_even_if_total_unchanged(self):
        with closing(sqlite3.connect(self.ws.database)) as db, db:
            db.execute("""UPDATE time_entries SET team='Design'
               WHERE status='approved' AND team='Research' AND work_date LIKE '2026-04-%'""")
        current = run(self.ws, self.plan)
        self.assertTrue(current["reference"]["matched"])
        comparison = run(self.ws, replace(self.plan, compare=True))
        self.assertEqual(comparison["previous_total"], 1296)
        self.assertFalse(comparison["reference"]["matched"])

    def test_no_badge_on_incomplete_or_different_questions(self):
        for fields in [
            {"limit": 4},
            {"filters": (("team", "Design"),)},
            {"metric": "logged_hours"},
            {"period": "2026-04", "compare": True},
            {"group_by": None},
            {"period": "all"},
        ]:
            with self.subTest(fields=fields):
                self.assertIsNone(run(self.ws, replace(self.plan, **fields))["reference"])
        partial = replace(self.ws, as_of=date(2026, 5, 23))
        self.assertIsNone(run(partial, replace(self.plan, period="this_month"))["reference"])

    def test_scoped_database_does_not_inherit_full_reference(self):
        profile = self.root / "studio.toml"
        profile.write_text('scope = {team="Design"}\n' + profile.read_text())
        scoped = read_catalog(profile)
        self.assertFalse(scoped.references)
        self.assertIsNone(run(scoped, self.plan)["reference"])

    def test_malformed_and_inconsistent_controls(self):
        profile = self.root / "studio.toml"
        text = profile.read_text()
        for invalid in [
            text.replace("month = 2026-05-01", "month = 2026-05-19"),
            text.replace("total = 1212.5", "total = nan"),
            text.replace("month = 2026-04-01", "month = 2026-05-01"),
        ]:
            with self.assertRaises(ValueError):
                profile.write_text(invalid)
                read_catalog(profile)
        profile.write_text(
            text.replace('unit = "hours"', 'unit = "seconds"', 1).replace(
                "total = 1212.5", "total = 0"
            )
        )
        self.assertFalse(run(read_catalog(profile), self.plan)["reference"]["matched"])
