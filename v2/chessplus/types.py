"""Logical names only. A plan never contains a database identifier or SQL expression."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Plan:
    metric: str
    group_by: str | None = None
    period: str = "all"
    filters: tuple[tuple[str, str], ...] = ()
    compare: bool = False
    limit: int | None = None


@dataclass(frozen=True)
class Vocabulary:
    metrics: dict[str, tuple[str, ...]]
    dimensions: dict[str, tuple[str, ...]]
    values: dict[str, tuple[str, ...]]
    ambiguous: dict[str, tuple[str, ...]]
    labels: dict[str, str]


class Clarify(Exception):
    """No query should be run. The caller can use a concrete suggested question."""

    def __init__(self, message: str, suggestions: tuple[str, ...] = ()):
        super().__init__(message)
        self.message = message
        self.suggestions = suggestions
