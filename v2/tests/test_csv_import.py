import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from chessplus.catalog import CatalogError, read_catalog, readonly
from chessplus.csv_import import import_csv
from chessplus.engine import run
from chessplus.language import parse

EXAMPLES = Path(__file__).parents[1] / "examples"
PROFILE = (EXAMPLES / "support.toml").read_text(encoding="utf-8")
CSV = (EXAMPLES / "support.csv").read_bytes()


class CsvImportTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.profile = self.root / "support.toml"
        self.profile.write_text(PROFILE, encoding="utf-8")
        self.source = self.root / "source.csv"
        self.source.write_bytes(CSV)
        self.target = self.root / "support.sqlite"

    def test_example_is_scoped_and_reopens_with_exact_types(self):
        self.source.write_bytes(b"\xef\xbb\xbf" + CSV)
        ws = import_csv(self.profile, self.source)
        self.assertEqual(ws, read_catalog(self.profile))
        with readonly(ws.database) as db:
            types = {r["name"]: r["type"] for r in db.execute("PRAGMA table_info(tickets)")}
            self.assertNotIn("note", types)
            self.assertEqual(types["resolution_minutes"], "INTEGER")
            self.assertEqual(types["missed_sla"], "INTEGER")
            self.assertEqual(types["state"], "TEXT")
            sites = db.execute("SELECT site_name, COUNT(*) FROM tickets GROUP BY site_name")
            self.assertEqual(list(map(tuple, sites)), [("Harbor", 10)])
        self.assertNotIn("Shipping", ws.vocab.values["queue"])
        answers = [run(ws, parse(q, ws.vocab)) for q in ws.examples]
        self.assertEqual([report["total"] for report in answers], [5, 2.75, 2, 3])

    def test_hidden_metrics_and_unrelated_fields_are_not_imported(self):
        self.profile.write_text('visible_metrics = ["tickets"]\n' + PROFILE, encoding="utf-8")
        self.source.write_text(
            "queue_name,opened_on,site_name,contact_channel,extra\n"
            "L'équipe,2026-06-01,Harbor,Chat,unused\n",
            encoding="utf-8",
        )
        ws = import_csv(self.profile, self.source)
        with readonly(ws.database) as db:
            self.assertEqual(
                tuple(db.execute("SELECT * FROM tickets").fetchone()),
                ("2026-06-01", "Harbor", "L'équipe", "Chat"),
            )

    def test_bad_input_leaves_no_database_or_staging_files(self):
        for data in (
            b"",
            CSV.replace(b"opened_on", b"other"),
            CSV.replace(b"note", b"state"),
            CSV + b"too,few\n",
            CSV + b'"unterminated',
            CSV + b"\xff",
            CSV.replace(b"2026-05-02", b"2026-02-30"),
            CSV.replace(b",Billing,", b", Billing,"),
            CSV.replace(b",30,", b",0.5,"),
            CSV.replace(b",30,", b",9223372036854775808,"),
            CSV.replace(b",1,", b",true,"),
            CSV.replace(b",Harbor,", b",Ridge,"),
        ):
            with self.subTest(data=data[:100]):
                self.source.write_bytes(data)
                with self.assertRaises(CatalogError):
                    import_csv(self.profile, self.source)
                self.assertEqual(set(self.root.iterdir()), {self.source, self.profile})

    def test_rejects_conflicting_column_types_and_nonlocal_database_paths(self):
        for config in (
            PROFILE.replace('state = "resolved"', 'resolution_minutes = "30"'),
            PROFILE.replace("support.sqlite", "../elsewhere.sqlite"),
            PROFILE.replace("support.sqlite", "other.db"),
        ):
            self.profile.write_text(config, encoding="utf-8")
            with self.assertRaises(CatalogError):
                import_csv(self.profile, self.source)
            self.assertFalse(self.target.exists())

    def test_preserves_existing_destination(self):
        self.target.write_bytes(b"keep this file")
        with self.assertRaises(FileExistsError):
            import_csv(self.profile, self.source)
        self.assertEqual(self.target.read_bytes(), b"keep this file")
