"""Lex Russian and Simplified Chinese requests into the shared reporting grammar.

Only phrases bound by the active catalog are usable. Identifiers and filter
literals stay in the catalog. A localized phrase emits an opaque slot in the
intermediate grammar so even a customer named "top 5" stays a single value.
"""

import re
from collections import defaultdict
from dataclasses import replace

from .lexicon import translate, value_label
from .types import Clarify, Plan, Vocabulary


def detect_locale(question: str) -> str:
    """Prefer the first script so a later project name cannot change the command language."""
    match = re.search(r"(?P<zh>[\u4e00-\u9fff])|(?P<ru>[А-Яа-яЁё])", question)
    return match.lastgroup if match else "en"


# Extra forms beyond the catalog's display names, keyed by the source label.
_METRICS = {
    "Approved hours": (
        "утверждённых часов|утверждённым часам|одобренные часы|одобренных часов|подтверждённые часы|подтверждённых часов",
        "已批准的工时|已审批工时|已审批的工时|已审核工时|已审核的工时|审批通过的工时|批准工时|获批工时",
    ),
    "Logged hours": (
        "учтённых часов|учтённым часам|зарегистрированные часы|внесённые часы",
        "已登记的工时|登记工时|已记录工时|记录工时|已记录的工时",
    ),
    "Billable hours": (
        "оплачиваемых часов|оплачиваемым часам|часы к оплате",
        "可计费工时|可计费的工时",
    ),
    "Net sales": ("чистых продаж|чистым продажам|чистая выручка", "净销售收入"),
    "Orders": ("заказов|заказам|количество заказов", "订单数量|订单"),
    "Refunds": ("возвратов|возвратам|сумма возвратов", "退款额|退款"),
    "Tickets": ("заявок|заявкам|количество заявок", "工单数量|工单"),
    "Resolution hours": ("времени решения|время решения заявок", "解决时间"),
    "Breaches": ("нарушений сроков|нарушениям сроков", "超时工单|逾期工单数"),
}
_AMBIGUOUS = {"hours": ("часы|часов|часам", "工时"), "sales": ("продажи|продаж", "销售额|销售")}
# Russian dative plural, counted forms and filter qualifiers.
_DIMENSIONS = {
    "Project": ("проектам", "проекта|проектов", "проекта"),
    "Team": ("командам|отделам", "команды|команд|отдела|отделов", "команды|отдела"),
    "Region": ("регионам", "региона|регионов", "региона"),
    "Channel": ("каналам", "канала|каналов", "канала"),
    "Queue": ("очередям", "очереди|очередей", "очереди"),
    "Site": ("площадкам", "площадки|площадок", "площадки"),
}
_TEAMS = {
    "Design": "отдела дизайна|команды дизайна|дизайна",
    "Operations": "операционного отдела|операционной команды",
    "Engineering": "отдела разработки|команды разработки",
    "Research": "отдела исследований|исследовательской команды",
}
_OPERATORS = {
    "": (
        "покажи|покажите|сколько|сколько было|было|выведи|пожалуйста",
        "请|请问|显示|统计|查看|列出|展示|有多少|是多少|多少",
    ),
    "what about": ("а как насчёт|как насчёт|а если|а|теперь", "改为|换成|改看"),
    "instead": ("вместо этого", "呢"),
    "compare with previous period": (
        "сравни с предыдущим периодом|сравнить с предыдущим периодом|по сравнению с предыдущим периодом|сравни с прошлым периодом",
        "与上一期比较|与上一期对比|和上一期比较|对比上一期|与上期比较|与上期对比|与上个周期比较|与前一期对比|与前一期比较|和上一期对比",
    ),
    "compare with previous week": ("сравни с предыдущей неделей", "与前一周比较"),
    "compare with previous month": (
        "сравни с предыдущим месяцем|сравнить с предыдущим месяцем",
        "与前一个月比较",
    ),
    "compare with previous quarter": ("сравни с предыдущим кварталом", "与前一季度比较"),
    "compare with previous year": ("сравни с предыдущим годом", "与前一年比较"),
    "compare with last month": ("сравни с прошлым месяцем", "与上个月比较|与上月对比|和上月比较"),
    "no comparison": ("без сравнения|убери сравнение|отмени сравнение", "取消比较|取消对比|不比较"),
    "clear filters": (
        "сбрось фильтры|убери фильтры|очисти фильтры|сбросить фильтры|без фильтров",
        "清除筛选条件|清除筛选|取消筛选|重置筛选",
    ),
    "no limit": ("без ограничения|убери ограничение|покажи все группы", "取消限制|显示全部分组"),
    "grand total": ("общий итог|без группировки|убери группировку", "总计|合计|取消分组|不分组"),
}
_PERIODS = {
    "last week": ("прошлую неделю|прошлой неделе|предыдущую неделю", "上周|上星期|上个星期"),
    "this week": ("эту неделю|этой неделе|текущую неделю", "这周|本周|这个星期"),
    "last month": ("прошлый месяц|прошлом месяце|предыдущий месяц", "上个月|上月"),
    "this month": ("этот месяц|этом месяце|текущий месяц", "这个月|本月"),
    "last quarter": ("прошлый квартал|прошлом квартале|предыдущий квартал", "上季度|上个季度|上季"),
    "this quarter": ("этот квартал|этом квартале|текущий квартал", "本季度|这个季度|本季"),
    "last year": ("прошлый год|прошлом году|предыдущий год", "去年"),
    "this year": ("этот год|этом году|текущий год", "今年|本年"),
    "all dates": ("всё время|весь период", "所有日期|全部日期|全部时间"),
}
_MONTHS = "январь февраль март апрель май июнь июль август сентябрь октябрь ноябрь декабрь".split()
_IN_MONTH = (
    "январе феврале марте апреле мае июне июле августе сентябре октябре ноябре декабре".split()
)
_YEAR = r"(?:19[0-9]{2}|[2-9][0-9]{3})"
_UNKNOWN = "I couldn't match the full question. Use one metric and known filters."


def _forms(mapping, lang):
    for key, forms in mapping.items():
        for phrase in forms[lang == "zh"].split("|"):
            yield key, phrase


def _normalize(text):
    return " ".join(text.casefold().replace("ё", "е").split())


def _dates(text, lang):
    for period, phrase in _forms(_PERIODS, lang):
        yield phrase, period
        if lang == "ru":
            for intro in ("за ", "в ", "на "):
                yield intro + phrase, period
    if lang == "ru":
        names = {word: i for words in (_MONTHS, _IN_MONTH) for i, word in enumerate(words, 1)}
        month = "|".join(names)
        for m in re.finditer(rf"(?:(?:за|в) )?({month}) ({_YEAR})(?: года)?", text):
            yield m[0], f"{m[2]}-{names[m[1]]:02}"
        pattern = rf"(?:(?:за|в) )?({_YEAR}(?:-(?:0[1-9]|1[0-2]))?)(?: год[у]?)?"
    else:
        for m in re.finditer(rf"({_YEAR})年(0?[1-9]|1[0-2])月", text):
            yield m[0], f"{m[1]}-{int(m[2]):02}"
        pattern = rf"({_YEAR}(?:-(?:0[1-9]|1[0-2]))?)年?"
    for m in re.finditer(pattern, text):
        yield m[0], m[1]


def _dimensions(vocab, lang):
    for index, (key, aliases) in enumerate(vocab.dimensions.items()):
        token = f"d{index}"
        label = vocab.labels.get(key, aliases[0].title())
        name = translate(label, lang)
        if lang == "ru":
            by, counted, qualifiers = _DIMENSIONS.get(label, (name, name, name))
            for word in by.split("|"):
                for prefix in ("по ", "разбей по ", "разбить по ", "сгруппируй по "):
                    yield prefix + word, f"by {token}"
            for word in (*counted.split("|"), name):
                yield word, token
                yield word + " по", token + " by"
            for form in qualifiers.split("|"):
                yield "убери фильтр " + form, f"remove {token} filter"
        else:
            for word in (name, *aliases):
                yield word, token
                for prefix in ("按", "按每个", "各", "各个", "每个"):
                    for suffix in (
                        "",
                        "的",
                        "细分",
                        "划分的",
                        "分组",
                        "统计",
                        "统计的",
                        "汇总",
                        "查看",
                        "显示",
                    ):
                        yield prefix + word + suffix, f"by {token}"
                yield "清除" + word + "筛选", f"remove {token} filter"
        for n, value in enumerate(vocab.values.get(key, ())):
            binding = f"for {token} = v{n}"
            names = {value, value_label(value, lang)}
            if lang == "ru":
                if label == "Team" and value in _TEAMS:
                    names.update(_TEAMS[value].split("|"))
                for v in names:
                    for prefix in ("только для ", "для ", "только "):
                        yield prefix + v, binding
                        for qualifier in qualifiers.split("|"):
                            yield prefix + qualifier + " " + v, binding
            else:
                for v in names:
                    for word in (v + name, name + "为" + v, name + "是" + v):
                        yield word, binding
                        yield "只看" + word, binding
                        yield "仅" + word, binding
                        yield word + "的", binding
                        yield "只看" + word + "的", binding
                    yield "只看" + v, binding


def _phrases(text, vocab, lang):
    for token, phrase in _forms(_OPERATORS, lang):
        yield phrase, token
    for phrase, period in _dates(text, lang):
        yield phrase, period
        if lang == "zh":
            yield phrase + "的", period
    yield from _dimensions(vocab, lang)
    if lang == "ru":
        pattern = r"топ[ -]([0-9]+)"
    else:
        pattern = r"(?:最多的|排名)?前 *([0-9]+) *(?:个|名)?"
    for m in re.finditer(pattern, text):
        yield m[0], "top " + m[1]
    for i, (key, aliases) in enumerate(vocab.metrics.items()):
        label = vocab.labels[key]
        for phrase in (*aliases, translate(label, lang)):
            yield phrase, f"m{i}"
        if label in _METRICS:
            for _, phrase in _forms({label: _METRICS[label]}, lang):
                yield phrase, f"m{i}"
    for name, options in vocab.ambiguous.items():
        if name in _AMBIGUOUS:
            for _, phrase in _forms({name: _AMBIGUOUS[name]}, lang):
                yield phrase, tuple(options)
        else:
            yield name, tuple(options)


def _suggestion(text, start, phrase, label, lang):
    translated = translate(label, lang)
    # Russian "сколько часов" requires the genitive plural after substitution.
    if lang == "ru" and label in _METRICS:
        if phrase in {"часов", "продаж", "часам"}:
            forms = _METRICS[label][0].split("|")
            translated = forms[1 if phrase == "часам" else 0]
        if start and translated != label:
            translated = translated.lower()
    return text[:start] + translated + text[start + len(phrase) :]


def localize(
    question: str, vocab: Vocabulary, previous: Plan | None, parse, *, suggest=True
) -> Plan:
    """Scan longest unambiguous phrases, then reuse English slot validation and inheritance."""
    lang = detect_locale(question)
    source = " ".join(question.split())
    text = _normalize(source)
    original_len = len(text)
    phrases = defaultdict(set)
    for phrase, token in _phrases(text, vocab, lang):
        phrase = _normalize(phrase)
        if phrase and phrase in text:
            phrases[phrase].add(token)
    tokens = []
    while text:
        matches = (
            p
            for p in phrases
            if text.startswith(p)
            and (lang == "zh" or len(text) == len(p) or text[len(p)] in " .!?,")
        )
        phrase = max(matches, key=len, default=None)
        if not phrase:
            raise Clarify(_UNKNOWN)
        if len(phrases[phrase]) > 1:
            raise Clarify("That name has several meanings. Specify its dimension or full label.")
        token = next(iter(phrases[phrase]))
        tail = text[len(phrase) :]
        if isinstance(token, tuple):
            choices = []
            if suggest:
                start = original_len - len(text)
                for key in token:
                    candidate = _suggestion(source, start, phrase, vocab.labels[key], lang)
                    if len(candidate) > 500:
                        continue
                    try:
                        localize(candidate, vocab, previous, parse, suggest=False)
                    except Clarify:
                        continue
                    choices.append(candidate)
            raise Clarify("Which metric did you mean?", tuple(choices))
        if token:
            tokens.append(token)
        text = tail.lstrip(" ,，")
        if re.fullmatch("[.!?。？！]+", text):
            break
    slots = replace(
        vocab,
        metrics={key: (f"m{i}",) for i, key in enumerate(vocab.metrics)},
        dimensions={key: (f"d{i}",) for i, key in enumerate(vocab.dimensions)},
        values={
            key: tuple(f"v{i}" for i in range(len(values))) for key, values in vocab.values.items()
        },
        ambiguous={},
    )
    if previous:
        try:
            previous = replace(
                previous,
                filters=tuple((k, f"v{vocab.values[k].index(v)}") for k, v in previous.filters),
            )
        except (KeyError, ValueError):
            raise Clarify("That filter is unavailable in the current workspace.") from None
    result = parse(" ".join(tokens), slots, previous, suggest=False)
    return replace(
        result, filters=tuple((k, vocab.values[k][int(v[1:])]) for k, v in result.filters)
    )
