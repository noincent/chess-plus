"""Bounded in-process conversation state. Only approved plans are retained."""

import secrets
import time
from collections import OrderedDict
from threading import Lock

from .calendar import periods
from .engine import run
from .language import parse
from .templates import bind, template, title
from .types import Clarify, Plan


class SessionExpired(ValueError):
    pass


class History:
    def __init__(self, capacity=256, ttl=1800):
        self.capacity = capacity
        self.ttl = ttl
        self._plans = OrderedDict()
        self._lock = Lock()

    def save(self, workspace, plan):
        token = secrets.token_urlsafe(24)
        with self._lock:
            self._plans[token] = (workspace, plan, time.monotonic() + self.ttl)
            while len(self._plans) > self.capacity:
                self._plans.popitem(last=False)
        return token

    def parent(self, workspace, token) -> Plan | None:
        if token is None:
            return None
        with self._lock:
            entry = self._plans.get(token)
            if entry and entry[0] == workspace and entry[2] > time.monotonic():
                return entry[1]
        raise SessionExpired("This result is unavailable in this workspace. Start a new analysis.")


def changes(ws, old, new):
    if old is None:
        return []
    names = ws.vocab.labels

    def describe(p):
        return {
            "Metric": names[p.metric],
            "Grouping": names.get(p.group_by, "Total"),
            "Period": periods(p.period, ws.as_of, p.compare)[0]["label"],
            "Compare": "On" if p.compare else "Off",
            "Limit": p.limit or "All",
            **{f"{names[key]} filter": dict(p.filters).get(key, "All") for key in ws.dimensions},
        }

    before, after = describe(old), describe(new)
    return [f"{k}: {before[k]} → {v}" for k, v in after.items() if v != before[k]]


def next_steps(ws, plan):
    prompts = []
    if plan.period != "all" and not plan.compare:
        prompts.append("Compare with the previous period")
    if plan.filters:
        prompts.append("Clear filters")
    for k, d in ws.dimensions.items():
        if k != plan.group_by and k not in dict(plan.filters):
            prompts.append(f"Break that down by {d.label.lower()}")
            values = ws.vocab.values[k]
            if len(values) > 1:
                value = values[0]
                for phrase in (f"Only for {value}", f"Only for {d.label.lower()} {value}"):
                    try:
                        proposed = parse(phrase, ws.vocab, plan)
                    except Clarify:
                        continue
                    if dict(proposed.filters) == (dict(plan.filters) | {k: value}):
                        prompts.append(phrase)
                        break
            break
    for k, m in ws.metrics.items():
        if k != plan.metric:
            prompts.append(f"What about {m.label.lower()}?")
    return prompts[:3]


class Reports:
    def __init__(self, workspaces, planner, planner_name="rules", demo=False):
        self.spaces = {w.id: w for w in workspaces}
        if not self.spaces or len(self.spaces) != len(workspaces):
            raise ValueError("Provide distinct workspaces")
        self.planner = planner
        self.planner_name = planner_name
        self.demo = demo
        self.history = History()

    def ask(self, workspace, question, session=None):
        ws = self.spaces[workspace]
        old = self.history.parent(ws.id, session)
        try:
            if not question.strip() or len(question) > 500:
                raise Clarify("Ask a question of 1 to 500 characters.")
            plan = self.planner(question.strip(), ws.vocab, old)
            return self._execute(ws, plan, old, question.strip(), self.planner_name)
        except Clarify as exc:
            return {
                "status": "clarify",
                "session": session,
                "message": exc.message,
                "suggestions": exc.suggestions or ws.examples[:3],
            }

    def apply_template(self, workspace, data):
        ws = self.spaces[workspace]
        plan = bind(ws, data)
        return self._execute(ws, plan, None, title(ws, plan), "template")

    def _execute(self, ws, plan, old, question, planner):
        report = run(ws, plan)
        report.update(
            session=self.history.save(ws.id, plan),
            question=question,
            planner=planner,
            template=template(ws, plan),
            changes=changes(ws, old, plan),
            suggestions=next_steps(ws, plan),
        )
        return report
