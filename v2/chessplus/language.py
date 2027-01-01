"""A deliberately small, catalog-driven reporting language.

Every word must belong to a known phrase. A follow-up patches a previous plan,
never SQL or result rows. The engine independently validates the finished plan.
"""

import re

from .multilingual import detect_locale, localize
from .types import Clarify, Plan, Vocabulary

_MONTHS = "january february march april may june july august september october november december"
_MONTH_NUMBERS = {s: n for n, name in enumerate(_MONTHS.split(), 1) for s in (name, name[:3])}
_GRAIN = r"week|month|quarter|year"
_YEAR = r"(?!9999)(?:19[0-9]{2}|[2-9][0-9]{3})"
_COMPARISON = (
    r"(?:compare(?:d)?(?: (?:it|that|this))?(?: to| with| against)|vs\.?|versus|against)"
    r" (?:the )?(?:(?:previous|prior|last) (period|" + _GRAIN + r")"
    r"|(period|" + _GRAIN + r") before)"
)
# Punctuation can be part of a catalog name. Consume a separator only after
# choosing the longest matching phrase, never by rewriting the whole question.
_SEPARATOR = re.compile(r"(?: ?[.!?]+$| *, *| |$)")


def _normalize(text: str) -> str:
    return " ".join(text.casefold().split())


class _Reader:
    """Consume phrases from the left without skipping unknown modifiers."""

    def __init__(self, text):
        self.text = text

    def _advance(self, end):
        self.text = self.text[_SEPARATOR.match(self.text, end).end() :]

    def take(self, pattern):
        match = re.match(rf"(?:{pattern})(?={_SEPARATOR.pattern})", self.text)
        if match:
            self._advance(match.end())
        return match

    def phrase(self, aliases):
        # Match "sales channel" before "sales". Equal matches must be resolved
        # explicitly, e.g. when two dimensions contain the same value.
        matches = [
            (phrase, key)
            for key, names in aliases.items()
            for name in names
            if (phrase := _normalize(name))
            and self.text.startswith(phrase)
            and _SEPARATOR.match(self.text, len(phrase))
        ]
        if not matches:
            return None
        phrase = max((p for p, _ in matches), key=len)
        keys = {key for p, key in matches if p == phrase}
        if len(keys) != 1:
            raise Clarify("That name has several meanings. Specify its dimension or full label.")
        self._advance(len(phrase))
        return keys.pop()


def _period(reader):
    if reader.take("all time|all dates"):
        return "all"
    if m := reader.take(r"(this|last|previous|current|prior) (" + _GRAIN + ")"):
        return ("this_" if m[1] in ("this", "current") else "last_") + m[2]
    if m := reader.take(_YEAR + r"(?:-(?:0[1-9]|1[0-2]))?"):
        return m[0]
    if m := reader.take("(" + "|".join(_MONTH_NUMBERS) + r")\.? (" + _YEAR + ")"):
        return f"{m[2]}-{_MONTH_NUMBERS[m[1]]:02}"
    return None


def _grain(period):
    if "_" in period:
        return period.split("_")[1]
    return "month" if "-" in period else "year"


def _filter(reader, vocab):
    # An optional dimension disambiguates repeated names and catches mismatches
    # such as "for team Beacon" when Beacon is a project. Match "Design team"
    # before "Design" so a suffix can resolve the same ambiguity as a prefix.
    dimension = reader.phrase(vocab.dimensions)
    if dimension:
        reader.take("is|=|equals")
    values = {}
    for key, names in vocab.values.items():
        if dimension and dimension != key:
            continue
        suffixes = () if dimension else vocab.dimensions[key]
        for value in names:
            values[key, value] = (value, *(f"{value} {d}" for d in suffixes))
    pair = reader.phrase(values)
    if not pair:
        raise Clarify("Choose an available filter value from the workspace.")
    return pair


def parse(question: str, vocab: Vocabulary, previous: Plan | None = None) -> Plan:
    """Parse an explicit request or revise only the slots named in a follow-up."""
    if not isinstance(question, str) or not question.strip() or len(question) > 500:
        raise Clarify("Ask a question of 1 to 500 characters.")
    if detect_locale(question) != "en":
        # Existing English questions may contain non-Latin names from a custom catalog.
        try:
            return _parse(question, vocab, previous, suggest=True)
        except Clarify:
            return localize(question, vocab, previous, _parse)
    return _parse(question, vocab, previous, suggest=True)


def _parse(question, vocab, previous, *, suggest):
    if not isinstance(question, str) or not question.strip() or len(question) > 500:
        raise Clarify("Ask a question of 1 to 500 characters.")
    text = _normalize(question)
    reader = _Reader(text)
    reader.take("please")
    follow = reader.take("what about|how about|same for|same but|and|now|instead|switch to")
    if follow and follow[0] == "same for":
        reader.text = "for " + reader.text
    reader.take(
        r"(?:(?:can|could|would) you )?(?:show|give|tell|list|display)(?: me| us)?"
        r"|how many|how much|what (?:is|was|were|are)|what's"
    )
    reader.take("the|our")
    metric = group = period = limit = comparison = None
    filters = {}
    clear = set()
    reset_filters = remove_group = remove_limit = False
    relative_target = None
    aliases = dict(vocab.metrics)
    for term, keys in vocab.ambiguous.items():
        aliases[tuple(keys)] = (*aliases.get(tuple(keys), ()), term)
    while reader.text:
        if re.fullmatch(r"instead[.!?]*", reader.text):
            follow = True
            break
        if m := reader.take(_COMPARISON):
            if comparison is not None:
                raise Clarify("Use one comparison with the previous period.")
            comparison = m[1] or m[2]
            if " last " in m[0] and comparison != "period":
                relative_target = comparison
        elif comparison == "period" and (
            m := reader.take(r"(?:with|to) (?:the )?(last|previous|prior) (period|" + _GRAIN + ")")
        ):
            comparison = m[2]
            if m[1] == "last" and comparison != "period":
                relative_target = comparison
        elif reader.take(
            "compare with previous|compare to previous|compare it|compare that|compare"
        ):
            if comparison is not None:
                raise Clarify("Use one comparison with the previous period.")
            comparison = "period"
        elif reader.take("no comparison|without comparison|remove comparison|stop comparing"):
            if comparison is not None:
                raise Clarify("Use one comparison instruction.")
            comparison = False
        elif reader.take(
            "remove (?:all )?filters|clear (?:all )?filters|without filters|all filters off"
        ):
            reset_filters = True
        elif reader.take("remove (?:the )?grouping|no grouping|overall total|grand total"):
            remove_group = True
        elif reader.take("show all groups|all groups|no limit|remove (?:the )?limit"):
            remove_limit = True
        elif m := reader.take(r"top ([0-9]+)"):
            if limit is not None or not 1 <= int(m[1]) <= 50:
                raise Clarify("Specify a single top count between 1 and 50.")
            limit = int(m[1])
            if key := reader.phrase(vocab.dimensions):
                if group is not None:
                    raise Clarify("Group by one dimension at a time.")
                group = key
                if reader.take("by|ranked by") and not reader.text:
                    raise Clarify("Specify which metric to rank.")
        elif val := _period(reader):
            if period:
                raise Clarify("Choose one reporting period or compare it with the previous period.")
            period = val
        elif reader.take(
            r"(?:(?:break(?: it| that| this)? down|split(?: it| that)?|group(?:ed)?|broken down) )?"
            r"(?:by|per|across|for each)"
        ):
            key = reader.phrase(vocab.dimensions)
            if not key or group is not None:
                raise Clarify("Group by one available dimension at a time.")
            group = key
        elif m := reader.take("all|remove(?: the)?|clear(?: the)?"):
            key = reader.phrase(vocab.dimensions)
            if not key or (m[0] != "all" and not reader.take("filter")):
                raise Clarify("Name the filter to remove, or ask to clear filters.")
            clear.add(key)
        elif m := reader.take(
            r"(?:(?:only|just) )?(?:for|in|during|where|on|filter by)|only|just|and"
        ):
            reader.take("the")
            if m[0] in {"in", "during", "for", "on"} and (val := _period(reader)):
                if period:
                    raise Clarify("Choose a single reporting period.")
                period = val
            else:
                key, value = _filter(reader, vocab)
                if key in filters:
                    raise Clarify("Use one filter value per dimension.")
                filters[key] = value
        else:
            before = reader.text
            key = reader.phrase(aliases)
            if not key and reader.take("total(?: of)?|sum of|our"):
                before = reader.text
                key = reader.phrase(aliases)
            if isinstance(key, tuple):
                # Suggest only complete questions. An unknown filter in the
                # original must not disappear when the metric is clarified.
                choices = []
                if suggest:
                    prefix = text[: len(text) - len(before)]
                    for choice in key:
                        candidate = (prefix + vocab.labels[choice] + " " + reader.text).strip()
                        try:
                            _parse(candidate, vocab, previous, suggest=False)
                        except Clarify:
                            continue
                        choices.append(candidate)
                raise Clarify("Which metric did you mean?", tuple(choices))
            if not key or metric:
                raise Clarify(
                    "I couldn't match the full question. Use one metric and known filters."
                )
            metric = key

    if clear & filters.keys() or (group and remove_group) or (limit and remove_limit):
        raise Clarify("Use a single instruction for each filter, grouping or limit.")
    if not (
        metric
        or group
        or period
        or filters
        or clear
        or reset_filters
        or remove_group
        or limit
        or remove_limit
        or comparison is not None
    ):
        raise Clarify("Name a metric or a change to the current report.")
    # A new, explicit metric question starts clean. An elliptical change keeps
    # every untouched slot. Nothing mutates the accepted plan on failure.
    base = previous if previous and (follow or not metric) else Plan("")
    metric = metric or base.metric
    if not metric:
        raise Clarify("Name a metric to start a report.")
    group = None if remove_group else group or base.group_by
    limit = None if remove_group or remove_limit else limit or base.limit
    if limit and not group:
        raise Clarify("Specify the dimension to rank.")
    period = period or base.period
    compare = base.compare if comparison is None else bool(comparison)
    if compare and period == "all":
        raise Clarify("Choose a week, month, quarter or year to compare.")
    if comparison and comparison not in ("period", _grain(period)):
        raise Clarify("Compare with the preceding period of the same length.")
    if relative_target and period != "this_" + relative_target:
        raise Clarify("Use 'compare with the previous period' for a historical report.")
    inherited = {} if reset_filters else {k: v for k, v in base.filters if k not in clear}
    return Plan(
        metric,
        group,
        period,
        tuple(sorted((inherited | filters).items())),
        compare,
        limit,
    )
