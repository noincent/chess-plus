"""Test planner semantics independently of SQL execution and demo data."""

import unittest
from dataclasses import replace

from chessplus.language import parse
from chessplus.types import Clarify, Plan, Vocabulary

VOCAB = Vocabulary(
    metrics={
        "approved": ("approved hours", "hours approved"),
        "logged": ("logged hours", "hours did we log"),
        "billed": ("billable hours", "hours billed"),
    },
    dimensions={
        "project": ("project", "projects"),
        "team": ("team", "teams", "department"),
    },
    values={
        "project": ("Beacon", "Beacon Hill", "West-3"),
        "team": ("Design", "Field Support"),
    },
    ambiguous={"hours": ("logged", "approved", "billed")},
    labels={
        "approved": "Approved hours",
        "logged": "Logged hours",
        "billed": "Billable hours",
    },
)


class LanguageTests(unittest.TestCase):
    def test_explicit_questions(self):
        cases = {
            "Show approved hours by project last month": Plan("approved", "project", "last_month"),
            "How many hours did we log last month?": Plan("logged", period="last_month"),
            "Can you show me the logged hours per department in 2025?": Plan(
                "logged", "team", "2025"
            ),
            "Top 3 projects by billable hours last quarter": Plan(
                "billed", "project", "last_quarter", limit=3
            ),
            "HOURS APPROVED by team in May 2026": Plan("approved", "team", "2026-05"),
            "Logged hours for Beacon Hill in Feb 2024": Plan(
                "logged", period="2024-02", filters=(("project", "Beacon Hill"),)
            ),
            "Billable hours for the Design team this week vs last week": Plan(
                "billed",
                period="this_week",
                filters=(("team", "Design"),),
                compare=True,
            ),
            "Approved hours in 2025-10 by team compared with the previous month": Plan(
                "approved", "team", "2025-10", compare=True
            ),
            "Logged hours where team is field support and project = West-3": Plan(
                "logged", filters=(("project", "West-3"), ("team", "Field Support"))
            ),
        }
        for query, expected in cases.items():
            with self.subTest(query=query):
                self.assertEqual(parse(query, VOCAB), expected)

    def test_follow_up_is_a_patch_without_mutating_the_prior_plan(self):
        parent = Plan("approved", "project", "last_month", limit=2)
        filtered = parse("Only for Design", VOCAB, parent)
        self.assertEqual(filtered, replace(parent, filters=(("team", "Design"),)))
        compared = parse("Compare with the previous month", VOCAB, filtered)
        self.assertEqual(compared, replace(filtered, compare=True))
        regrouped = parse("Break that down by team", VOCAB, compared)
        self.assertEqual(regrouped, replace(compared, group_by="team"))
        changes = {
            "What about billable hours?": {"metric": "billed"},
            "Logged hours instead": {"metric": "logged"},
            "By project": {"group_by": "project"},
            "Only for Field Support": {"filters": (("team", "Field Support"),)},
            "In October 2025": {"period": "2025-10"},
            "Clear filters": {"filters": ()},
            "All teams": {"filters": ()},
            "Remove the team filter": {"filters": ()},
            "No comparison": {"compare": False},
            "Grand total": {"group_by": None, "limit": None},
            "Show all groups": {"limit": None},
        }
        for query, patch in changes.items():
            with self.subTest(query=query):
                self.assertEqual(parse(query, VOCAB, regrouped), replace(regrouped, **patch))
        self.assertEqual(
            parse("Logged hours this year", VOCAB, regrouped),
            Plan("logged", period="this_year"),
        )
        self.assertEqual(parent, Plan("approved", "project", "last_month", limit=2))

    def test_ambiguous_metric_suggestions_preserve_constraints(self):
        with self.assertRaises(Clarify) as caught:
            parse("Show hours by project for Design last month", VOCAB)
        choices = caught.exception.suggestions
        self.assertEqual(len(choices), 3)
        for query, metric in zip(choices, ("logged", "approved", "billed"), strict=True):
            self.assertEqual(
                parse(query, VOCAB),
                Plan(metric, "project", "last_month", (("team", "Design"),)),
            )

    def test_different_vocabulary_with_overlapping_names(self):
        retail = Vocabulary(
            metrics={"orders": ("orders",), "net": ("net sales",)},
            dimensions={"source": ("sales channel",), "region": ("region",)},
            values={"source": ("Online", "Direct"), "region": ("Direct", "North")},
            ambiguous={"sales": ("net", "orders")},
            labels={"net": "Net sales", "orders": "Orders"},
        )
        self.assertEqual(
            parse("Net sales by region last month", retail),
            Plan("net", "region", "last_month"),
        )
        self.assertEqual(
            parse("Orders by sales channel for region Direct", retail),
            Plan("orders", "source", filters=(("region", "Direct"),)),
        )
        with self.assertRaises(Clarify):
            parse("Orders for Direct", retail)

    def test_punctuation_in_a_label_is_distinct_from_sentence_punctuation(self):
        projects = ("Acme", "Acme Inc", "Acme, Inc.", "O'Connor & Co.", "Studio!")
        vocab = replace(VOCAB, values={**VOCAB.values, "project": projects})
        parent = Plan("logged", "team", "last_month")
        for label in projects:
            expected = replace(parent, filters=(("project", label),))
            for question in (
                f"Only for {label}",
                f"Only for project {label}?",
                f"Logged hours for {label}, by team last month.",
                f"Logged hours for {label} instead?",
            ):
                with self.subTest(question=question):
                    self.assertEqual(parse(question, vocab, parent), expected)
        with self.assertRaises(Clarify):
            parse("Logged hours for Acme, Unknown", vocab)
        with self.assertRaises(Clarify) as caught:
            parse("Hours for Acme, Inc., by team last month?", vocab)
        self.assertEqual(len(caught.exception.suggestions), 3)
        for question in caught.exception.suggestions:
            self.assertEqual(parse(question, vocab).filters, (("project", "Acme, Inc."),))

    def test_duplicate_label_requires_a_dimension(self):
        label = "Oak, Ltd."
        vocab = replace(VOCAB, values={"team": (label,), "project": (label,)})
        with self.assertRaises(Clarify):
            parse("Logged hours for Oak, Ltd.", vocab)
        for name in vocab.dimensions:
            for value in (f"{name} {label}", f"{label} {name}"):
                with self.subTest(value=value):
                    self.assertEqual(
                        parse(f"Logged hours for {value}?", vocab),
                        Plan("logged", filters=((name, label),)),
                    )

    def test_unsupported_details_never_disappear(self):
        parent = Plan("approved", "project", "last_month")
        for query in (
            "",
            "Show me",
            "random",
            "approved hours for unavailable",
            "approved hours for Design or Beacon",
            "approved hours for Design and Unknown",
            "logged hours for team Beacon",
            "for Design excluding interns",
            "approved hours in 2025-13",
            "approved hours yesterday",
            "logged hours last week this week",
            "approved hours by team and project",
            "logged hours by team by project",
            "top 51 projects",
            "top 0 teams",
            "top 3 projects by",
            "compare with the previous year",
            "billable hours + refunds",
            "approved hours; select *",
            "approved hours for Design and Field Support",
            "last 90 days",
            "team = ?",
            "logged hours by project for",
            "average approved hours by project",
            "logged hours in 2025-05-04",
            "hours by team for Atlantis",
            "approved hours " + "x" * 501,
        ):
            with self.subTest(query=query), self.assertRaises(Clarify):
                parse(query, VOCAB, parent)

    def test_explicit_comparison_target_must_agree_with_the_period(self):
        current = Plan("approved", period="this_month", compare=True)
        for query in (
            "compare approved hours this month with last month",
            "approved hours this month vs last month",
            "approved hours this month compared to the previous period",
        ):
            self.assertEqual(parse(query, VOCAB), current)
        with self.assertRaises(Clarify):
            parse("approved hours last month vs last month", VOCAB)
        # On a prior report, "compare last month" sets the target period while
        # "compare with the previous month" compares the selected period.
        self.assertEqual(
            parse("compare last month", VOCAB, current),
            replace(current, period="last_month"),
        )

    def test_no_metric_without_session_and_no_implicit_period_or_group(self):
        for query in (
            "Only for Design",
            "by project",
            "last quarter",
            "compare",
            "top 3 logged hours",
            "compare approved hours",
        ):
            with self.subTest(query=query), self.assertRaises(Clarify):
                parse(query, VOCAB)
