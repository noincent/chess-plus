"""Operator-controlled bindings. No user or model input is parsed as SQL."""

import re
import sqlite3
import time
import tomllib
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .references import Reference, references
from .types import Vocabulary


class CatalogError(ValueError):
    """An operator needs to correct a mapping or its database."""


def require(ok, message):
    if not ok:
        raise CatalogError(message)


def name(value):
    require(
        isinstance(value, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value),
        f"Invalid identifier {value!r}",
    )
    return value


def ident(value):
    return f'"{name(value)}"'


def string(value):
    require(isinstance(value, str) and value.strip(), "Expected non-empty text")
    return value.strip()


def words(items):
    require(isinstance(items, list), "Expected a list of strings")
    return tuple(string(item) for item in items)


def fields(section, required, optional=()):
    require(isinstance(section, dict), "Expected a TOML table")
    missing = set(required) - section.keys()
    extra = section.keys() - set(required) - set(optional)
    require(not missing, f"Missing settings {sorted(missing)}")
    require(not extra, f"Unknown settings {sorted(extra)}")


def constants(values):
    require(isinstance(values, dict), "Expected exact-match constraints")
    for key, value in values.items():
        name(key)
        require(type(value) in (str, int), f"{key} needs an integer or string value")
    return dict(values)


@dataclass(frozen=True)
class Metric:
    label: str
    definition: str
    unit: str
    aliases: tuple[str, ...]
    column: str | None
    subtract: str | None
    divisor: int
    where: dict[str, str | int]

    @classmethod
    def load(cls, row):
        fields(
            row,
            ["label", "definition", "unit", "aliases"],
            ["column", "subtract", "divisor", "where", "count"],
        )
        require(("column" in row) != ("count" in row), "Use a column or count = true")
        if "count" in row:
            require(
                row["count"] is True and not {"subtract", "divisor"}.intersection(row),
                "A count metric counts rows only",
            )
        divisor = row.get("divisor", 1)
        require(type(divisor) is int and divisor > 0, "divisor must be a positive integer")
        return cls(
            string(row["label"]),
            string(row["definition"]),
            string(row["unit"]),
            words(row["aliases"]),
            name(row["column"]) if "column" in row else None,
            name(row["subtract"]) if "subtract" in row else None,
            divisor,
            constants(row.get("where", {})),
        )

    def measure(self):
        if not self.column:
            return "1"
        result = ident(self.column)
        if self.subtract:
            result += " - " + ident(self.subtract)
        return f"({result})"


@dataclass(frozen=True)
class Dimension:
    label: str
    column: str
    aliases: tuple[str, ...]


@contextmanager
def readonly(path: Path):
    # A connection belongs to exactly one request, even on concurrent workspaces.
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)
    try:
        conn.execute("PRAGMA query_only = ON")
        conn.execute("PRAGMA trusted_schema = OFF")
        deadline = time.monotonic() + 3
        conn.set_progress_handler(lambda: int(time.monotonic() > deadline), 2000)
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN")  # Validation and query see the same snapshot.
        yield conn
    finally:
        conn.close()


@dataclass(frozen=True)
class Workspace:
    id: str
    title: str
    description: str
    database: Path
    table: str
    day: str
    as_of: date
    metrics: dict[str, Metric]
    dimensions: dict[str, Dimension]
    scope: dict[str, str | int]
    vocab: Vocabulary
    examples: tuple[str, ...]
    references: dict[tuple[str, str, str], Reference]

    @property
    def scope_label(self):
        return (
            ", ".join(f"{self.dimensions[k].label} = {v}" for k, v in self.scope.items())
            or "All records"
        )

    def info(self):
        return {
            "id": self.id,
            "name": self.title,
            "description": self.description,
            "as_of": self.as_of.isoformat(),
            "scope": self.scope_label,
            "starter": self.examples[0],
            "examples": self.examples,
            "metrics": [self.metric_info(k) for k in self.metrics],
            "dimensions": [
                {"key": k, "label": d.label, "values": self.vocab.values[k]}
                for k, d in self.dimensions.items()
            ],
        }

    def metric_info(self, key):
        m = self.metrics[key]
        return {"key": key, "label": m.label, "definition": m.definition, "unit": m.unit}


def read_catalog(path: Path):
    with Path(path).open("rb") as stream:
        config = tomllib.load(stream)
    required = [
        "id",
        "name",
        "description",
        "database",
        "table",
        "date_column",
        "metrics",
        "dimensions",
        "examples",
    ]
    fields(config, required, ["as_of", "ambiguous", "scope", "visible_metrics", "references"])
    anchor = config.get("as_of", date.today())
    require(type(anchor) is date and 1900 <= anchor.year <= 9998, "Use a TOML date for as_of")
    db = (Path(path).parent / string(config["database"])).resolve()
    require(db.is_file(), "Mapped SQLite file is missing")
    table, day = name(config["table"]), name(config["date_column"])
    dims = {}
    require(
        isinstance(config["dimensions"], dict) and isinstance(config["metrics"], dict),
        "Define dimensions and metrics in TOML tables",
    )
    for key, row in config["dimensions"].items():
        fields(row, ["label", "column", "aliases"])
        dims[name(key)] = Dimension(
            string(row["label"]), name(row["column"]), words(row["aliases"])
        )
    metrics = {name(k): Metric.load(row) for k, row in config["metrics"].items()}
    require(
        dims and metrics and not dims.keys() & metrics.keys(),
        "Use unique metric and dimension keys",
    )
    scope = constants(config.get("scope", {}))
    require(scope.keys() <= dims.keys(), "Scope must use logical dimensions")
    ambiguous = config.get("ambiguous", {})
    require(isinstance(ambiguous, dict), "Use a table for ambiguous terms")
    choices = {}
    for phrase, keys in ambiguous.items():
        options = words(keys)
        require(len(set(options)) >= 2 and set(options) <= metrics.keys(), "Invalid ambiguity rule")
        choices[string(phrase)] = options
    all_metrics = metrics
    if "visible_metrics" in config:
        visible = set(words(config["visible_metrics"]))
        require(visible and visible <= metrics.keys(), "Unknown or empty visible_metrics")
        metrics = {key: metric for key, metric in metrics.items() if key in visible}
        choices = {key: tuple(v for v in values if v in visible) for key, values in choices.items()}
        choices = {key: values for key, values in choices.items() if values}

    with readonly(db) as conn:
        values = inspect_source(conn, table, day, dims, metrics, scope, anchor)

    def aliases(key, item):
        return tuple(
            dict.fromkeys(
                [item.label.lower(), key.replace("_", " ")] + [a.lower() for a in item.aliases]
            )
        )

    vocab = Vocabulary(
        {k: aliases(k, m) for k, m in metrics.items()},
        {k: aliases(k, d) for k, d in dims.items()},
        values,
        choices,
        {k: item.label for k, item in (metrics | dims).items()},
    )
    examples = words(config["examples"])
    require(examples, "Supply at least one example question for this scope")
    return Workspace(
        name(config["id"]),
        string(config["name"]),
        string(config["description"]),
        db,
        table,
        day,
        anchor,
        metrics,
        dims,
        scope,
        vocab,
        examples,
        references(config.get("references", []), all_metrics, dims, scope, metrics),
    )


def inspect_source(conn, table, day, dims, metrics, scope, anchor):
    """Check the curated reporting source in the same read transaction as execution."""
    columns = {day} | {d.column for d in dims.values()}
    for m in metrics.values():
        columns.update({c for c in (m.column, m.subtract) if c})
        columns.update(m.where)
    match = " AND ".join(f"{ident(dims[k].column)} COLLATE BINARY = ?" for k in scope) or "1"
    args = tuple(scope.values())
    values = {}
    declared = {r["name"] for r in conn.execute(f"PRAGMA table_info({ident(table)})")}
    require(columns <= declared, f"Missing mapped columns {sorted(columns - declared)}")
    # Bound the vocabulary. A profile targets a curated reporting table or view.
    for k, d in dims.items():
        col = ident(d.column) + " COLLATE BINARY"
        rows = conn.execute(
            f"SELECT DISTINCT {col} FROM {ident(table)} WHERE {match} "
            f"AND {ident(day)} <= ? ORDER BY {col} LIMIT 201",
            (*args, anchor.isoformat()),
        ).fetchall()
        require(len(rows) <= 200, f"{k} has more than 200 values. Use a coarser grouping")
        labels = tuple(string(r[0]) for r in rows)
        require(
            all(len(x) <= 100 and x == r[0] for x, r in zip(labels, rows, strict=True))
            and len({x.casefold() for x in labels}) == len(labels),
            f"{k} needs unique, trimmed labels of at most 100 characters",
        )
        values[k] = labels
    # SQLite's numeric coercion can silently turn text amounts into zero.
    invalid = [
        f"typeof({ident(day)}) != 'text'",
        f"length({ident(day)}) != 10",
        f"date({ident(day)}, '+0 days') IS NOT {ident(day)}",
    ]
    numeric = {c for m in metrics.values() for c in (m.column, m.subtract) if c}
    invalid.extend(f"typeof({ident(c)}) NOT IN ('integer','real')" for c in sorted(numeric))
    problem = conn.execute(
        f"SELECT 1 FROM {ident(table)} WHERE ({match}) AND ({' OR '.join(invalid)}) LIMIT 1", args
    ).fetchone()
    require(problem is None, "Expected ISO dates (YYYY-MM-DD) and non-null numeric measures")
    if scope:
        require(any(values.values()), "The configured scope contains no records through as_of")
    return values
