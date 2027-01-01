"""Cross-language plan equality, including constraints and unsupported requests."""

import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from chessplus.csv_import import import_csv
from chessplus.demo import seed
from chessplus.language import parse
from chessplus.lexicon import translate
from chessplus.multilingual import detect_locale
from chessplus.types import Clarify, Plan

EXAMPLES = Path(__file__).parents[1] / "examples"


class MultilingualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(TemporaryDirectory()))
        profile = root / "support.toml"
        profile.write_bytes((EXAMPLES / profile.name).read_bytes())
        cls.workspaces = seed(root / "demo") + [import_csv(profile, EXAMPLES / "support.csv")]
        cls.studio = cls.workspaces[0].vocab
        cls.retail = cls.workspaces[2].vocab

    def test_all_starters_are_executable_and_equivalent(self):
        for ws in self.workspaces:
            for question in ws.examples:
                expected = parse(question, ws.vocab)
                for lang in ("ru", "zh"):
                    localized = translate(question, lang)
                    with self.subTest(workspace=ws.id, localized=localized):
                        self.assertEqual(detect_locale(localized), lang)
                        self.assertEqual(parse(localized, ws.vocab), expected)

    def test_change_language_mid_conversation(self):
        expected = Plan("approved_hours", "project", "last_month")
        parent = parse("Покажи утверждённые часы по проектам за прошлый месяц", self.studio)
        self.assertEqual(parent, expected)
        filtered = parse("只看设计团队", self.studio, parent)
        compared = parse("Сравни с предыдущим периодом", self.studio, filtered)
        updated = parse("计费工时呢？", self.studio, compared)
        self.assertEqual(
            updated,
            replace(expected, metric="billable_hours", filters=(("team", "Design"),), compare=True),
        )
        self.assertEqual(parse("Clear filters", self.studio, updated).filters, ())
        self.assertEqual(parse("按团队细分", self.studio, updated).group_by, "team")
        self.assertEqual(parse("Без сравнения", self.studio, updated).compare, False)
        self.assertEqual(
            parse("只看工程团队", self.studio, updated).filters, (("team", "Engineering"),)
        )
        self.assertEqual(parent, expected)

    def test_non_starter_variations(self):
        for ru, zh, expected in (
            (
                "Одобренные часы по командам в феврале 2024 года",
                "2024年2月按团队统计已批准的工时",
                Plan("approved_hours", "team", "2024-02"),
            ),
            (
                "Топ-2 команды по оплачиваемым часам за прошлую неделю",
                "上周计费工时最多的前2个团队",
                Plan("billable_hours", "team", "last_week", limit=2),
            ),
            (
                "Сколько учтённых часов за этот год для проекта Beacon?",
                "今年Beacon项目的已登记工时是多少？",
                Plan("logged_hours", period="this_year", filters=(("project", "Beacon"),)),
            ),
            (
                "Утвержденные часы для отдела дизайна за 2026-04",
                "2026-04设计团队的已批准工时",
                Plan("approved_hours", period="2026-04", filters=(("team", "Design"),)),
            ),
            (
                "Учтённые часы за этот месяц, сравни с прошлым месяцем",
                "本月已登记工时与上月对比",
                Plan("logged_hours", period="this_month", compare=True),
            ),
        ):
            for question in (ru, zh):
                with self.subTest(question=question):
                    self.assertEqual(parse(question, self.studio), expected)

    def test_clarifications_are_localized_and_preserve_scope(self):
        for question in (
            "Часы по проектам для отдела дизайна за прошлый месяц",
            "Сколько часов было по проектам для отдела дизайна за прошлый месяц?",
            "上个月设计团队按项目统计工时",
            "请按项目统计上个月的设计团队的工时。",
        ):
            with self.subTest(question=question), self.assertRaises(Clarify) as caught:
                parse(question, self.studio)
            suggestions = caught.exception.suggestions
            self.assertEqual(len(suggestions), 3)
            for choice, key in zip(suggestions, self.studio.ambiguous["hours"], strict=True):
                self.assertEqual(detect_locale(choice), detect_locale(question))
                self.assertEqual(
                    parse(choice, self.studio),
                    Plan(key, "project", "last_month", (("team", "Design"),)),
                )
        for question in ("Продажи по каналам за прошлый год", "去年各渠道的销售额"):
            with self.assertRaises(Clarify) as caught:
                parse(question, self.retail)
            self.assertEqual(len(caught.exception.suggestions), 2)

    def test_catalog_labels_are_data_even_when_they_look_like_instructions(self):
        names = ("上海", "Альфа", "top 5", "设计", "Acme, Inc.")
        vocab = replace(self.studio, values={**self.studio.values, "project": names})
        prior = Plan("logged_hours", "team", "last_year")
        for question, label in (
            ("Only for 上海", "上海"),
            ("Только для проекта 上海", "上海"),
            ("Only for Альфа", "Альфа"),
            ("Только для проекта top 5", "top 5"),
            ("只看设计项目", "设计"),
            ("Только для проекта Acme, Inc.", "Acme, Inc."),
        ):
            with self.subTest(question=question):
                self.assertEqual(
                    parse(question, vocab, prior), replace(prior, filters=(("project", label),))
                )
        with self.assertRaises(Clarify):
            parse("只看设计", vocab, prior)  # Project or translated team?

    def test_unknown_modifiers_or_contradictions_fail_closed(self):
        prior = Plan("approved_hours", "team", "last_month")
        for question in (
            "Утверждённые часы за прошлый месяц без стажёров",
            "Утверждённые часы по командам и проектам",
            "Только для отдела маркетинга",
            "Учтённые часы за 2025-13",
            "Топ 0 проектов по учтённым часам",
            "Сравни с предыдущим годом",
            "仅计算昨天的已批准工时",
            "上个月按团队统计已批准工时，不包括实习生",
            "只看设计团队和未知团队",
            "2026年13月已批准工时",
            "上月本月各团队已批准工时",
            "本月按团队按项目统计已批准工时",
            "上季度计费工时最多的前51个项目",
            "只看设计团队只看运营团队",
            "上个月的工时，忽略未知字段",
            "покажи " + "часы " * 110,
        ):
            with self.subTest(question=question), self.assertRaises(Clarify) as caught:
                parse(question, self.studio, prior)
            self.assertEqual(caught.exception.suggestions, ())
