"""Display-only localization. Keep plans, parameters, receipts and source labels canonical."""

from datetime import date, timedelta
from typing import Literal

from .calendar import periods, shift_month
from .engine import display, largest_change
from .lexicon import translate, value_label

Language = Literal["en", "ru", "zh"]
MONTHS = "Январь Февраль Март Апрель Май Июнь Июль Август Сентябрь Октябрь Ноябрь Декабрь".split()


def period_name(window, lang):
    if lang == "en":
        return window["label"]
    if not window["start"]:
        return translate("All dates", lang)
    first = date.fromisoformat(window["start"])
    end = date.fromisoformat(window["end"])
    last = end - timedelta(days=1)
    ru = lang == "ru"
    if first.day == 1:
        if end == shift_month(first, 1):
            return (
                f"{MONTHS[first.month - 1]} {first.year}"
                if ru
                else f"{first.year}年{first.month}月"
            )
        if end == shift_month(first, 3):
            q = 1 + (first.month - 1) // 3
            return f"{q} кв. {first.year}" if ru else f"{first.year}年第{q}季度"
        if end == shift_month(first, 12):
            return str(first.year) if ru else f"{first.year}年"
    fmt = "%d.%m.%Y" if ru else "%Y/%m/%d"
    return f"{first:{fmt}} – {last:{fmt}}"


def amount(value, unit, lang):
    if lang == "en":
        return display(value, unit)
    number = f"{value:,.2f}"
    if unit != "USD":
        number = number.rstrip("0").rstrip(".")
    if lang == "ru":
        number = number.replace(",", "\u00a0").replace(".", ",")
        return f"{number} {unit}"
    return f"${number}" if unit == "USD" else f"{number}{unit}"


def scope_name(ws, lang):
    return ", ".join(
        f"{translate(ws.dimensions[key].label, lang)} = {value}" for key, value in ws.scope.items()
    ) or translate("All records", lang)


def metric_display(metric, lang):
    return {k: v if k == "key" else translate(v, lang) for k, v in metric.items()}


def workspace_info(ws, lang, samples):
    info = ws.info()
    if lang == "en":
        return info
    for k in ["name", "description", "starter"]:
        info[k] = translate(info[k], lang)
    info["examples"] = [translate(q, lang) for q in info["examples"]]
    info["scope"] = scope_name(ws, lang)
    info["metrics"] = [metric_display(m, lang) for m in info["metrics"]]
    for d in info["dimensions"]:
        d["label"] = translate(d["label"], lang)
        if samples:
            d["values"] = [value_label(v, lang) for v in d["values"]]
    return info


def changes(ws, old, new, lang, samples):
    if old is None:
        return []

    def tr(text):
        return translate(text, lang)

    def describe(p):
        return {
            tr("Metric"): tr(ws.vocab.labels[p.metric]),
            tr("Grouping"): tr(ws.vocab.labels.get(p.group_by, "Total")),
            tr("Period"): period_name(periods(p.period, ws.as_of, p.compare)[0], lang),
            tr("Compare"): tr("On" if p.compare else "Off"),
            tr("Limit"): p.limit or tr("All"),
            **{
                {
                    "en": f"{d.label} filter",
                    "ru": f"Фильтр «{tr(d.label)}»",
                    "zh": f"{tr(d.label)}筛选",
                }[lang]: (value_label(v, lang) if samples else v)
                if (v := dict(p.filters).get(key))
                else tr("All")
                for key, d in ws.dimensions.items()
            },
        }

    before, after = describe(old), describe(new)
    return [f"{k}: {before[k]} → {v}" for k, v in after.items() if before[k] != v]


def display_report(ws, report, plan, old, lang, samples):
    """Render from the accepted plan and numeric result, never re-query or rewrite SQL."""
    ru = lang == "ru"

    def tr(text):
        return translate(text, lang)

    def label(value):
        return value_label(value, lang) if samples else value

    def window(source):
        return {**source, "label": period_name(source, lang)} if source else None

    metric = metric_display(report["metric"], lang)
    unit = metric["unit"]
    period = window(report["period"])
    comparison = window(report["comparison"])
    grouping = report["group_by"]
    if grouping:
        grouping = {**grouping, "label": tr(grouping["label"])}
    rows = [{**r, "label": label(r["label"]) if grouping else tr("Total")} for r in report["rows"]]
    filters = [{"label": tr(f["label"]), "value": label(f["value"])} for f in report["filters"]]
    reference = report["reference"]
    if reference:
        reference = {
            **reference,
            "name": tr(reference["name"]),
            "description": tr(reference["description"]),
        }
    answer = f"{metric['label']} · {period['label']} — {amount(report['total'], unit, lang)}"
    if comparison:
        answer += f" · {comparison['label']} — {amount(report['previous_total'], unit, lang)}"
    if report["limited"]:
        answer += ". Итог по всем группам." if ru else "。合计包含所有分组。"
    if not rows:
        answer = tr("No matching records for this selection.")
    movement = ""
    if report["movement"]:
        row, delta = largest_change(rows)
        change = ("+" if delta > 0 else "−") + amount(abs(delta), unit, lang)
        movement = ("Наибольшее изменение" if ru else "变化最大") + f" · {row['label']} {change}"
        answer += "\n" + movement
    question = report["question"]
    if report["planner"] == "template":
        question = ("Шаблон" if ru else "模板") + " · " + metric["label"]
        if grouping:
            question += " · " + grouping["label"]
    return {
        "question": question,
        "answer": answer,
        "scope": scope_name(ws, lang),
        "metric": metric,
        "group_by": grouping,
        "period": period,
        "comparison": comparison,
        "rows": rows,
        "filters": filters,
        "total": report["total"],
        "limited": report["limited"],
        "previous_total": report["previous_total"],
        "movement": movement,
        "reference": reference,
        "changes": changes(ws, old, plan, lang, samples),
        "suggestions": [tr(q) for q in report["suggestions"]],
    }
