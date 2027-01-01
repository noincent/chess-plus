"""Import a UTF-8 CSV into a new, scoped SQLite snapshot using a trusted profile."""

import csv
import os
import re
import sqlite3
import tomllib
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from .catalog import (
    CatalogError,
    Metric,
    Workspace,
    constants,
    ident,
    name,
    read_catalog,
    require,
    words,
)


def _layout(config):
    """Use declared roles only. Never guess types from CSV samples."""
    dimensions, metrics = config.get("dimensions"), config.get("metrics")
    require(
        isinstance(dimensions, dict) and isinstance(metrics, dict), "Define dimensions and metrics"
    )
    columns = {name(config.get("date_column")): str}
    scope = constants(config.get("scope", {}))
    require(scope.keys() <= dimensions.keys(), "Scope must use logical dimensions")
    restrictions = {}
    for key, dimension in dimensions.items():
        require(isinstance(dimension, dict), "Expected a dimension table")
        column = name(dimension.get("column"))
        columns[column] = str
        if key in scope:
            restrictions[column] = str(scope[key])

    def declare(column, kind):
        require(columns.setdefault(column, kind) is kind, f"Conflicting types for {column}")

    visible = words(config["visible_metrics"]) if "visible_metrics" in config else metrics
    require(visible and set(visible) <= metrics.keys(), "Unknown or empty visible_metrics")
    for key in visible:
        metric = Metric.load(metrics[key])
        for column in (metric.column, metric.subtract):
            if column:
                declare(column, int)
        for column, value in metric.where.items():
            declare(column, type(value))
    return columns, restrictions


def _records(stream, columns, restrictions):
    reader = csv.reader(stream, strict=True)
    header = next(reader, [])
    require(
        header and all(h and h == h.strip() and "\0" not in h for h in header),
        "Expected a CSV header with nonempty, trimmed names",
    )
    index = {h: i for i, h in enumerate(header)}
    require(len({h.casefold() for h in header}) == len(header), "Duplicate CSV header")
    missing = columns.keys() - index.keys()
    require(not missing, f"Missing CSV columns {sorted(missing)}")
    for row in reader:
        line = reader.line_num
        require(len(row) == len(header), f"CSV line {line} has the wrong number of fields")
        if any(row[index[k]] != value for k, value in restrictions.items()):
            continue
        values = []
        for key, kind in columns.items():
            value = row[index[key]]
            if kind is int:
                require(
                    re.fullmatch(r"-?[0-9]{1,19}", value) and -(2**63) <= int(value) < 2**63,
                    f"CSV line {line} needs an integer in {key}",
                )
            else:
                require(
                    value and value == value.strip() and "\0" not in value,
                    f"CSV line {line} needs nonempty, trimmed text in {key}",
                )
            values.append(kind(value))
        yield values


def import_csv(profile: Path, csv_file: Path) -> Workspace:
    """Validate in a private staging directory, then publish without replacing any file."""
    raw = profile.read_bytes()
    config = tomllib.loads(raw.decode("utf-8"))
    filename = config.get("database")
    require(
        isinstance(filename, str)
        and re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*\.sqlite", filename),
        "Use a bare .sqlite filename next to the profile",
    )
    target = profile.parent.resolve() / filename
    for suffix in ("", "-journal", "-wal", "-shm"):
        if os.path.lexists(str(target) + suffix):
            raise FileExistsError(
                "Database or SQLite sidecar already exists. Choose a new filename."
            )
    table = ident(config.get("table"))
    columns, restrictions = _layout(config)
    schema = ", ".join(
        f"{ident(key)} {'INTEGER' if kind is int else 'TEXT'} NOT NULL"
        for key, kind in columns.items()
    )
    placeholders = ", ".join("?" for _ in columns)
    with TemporaryDirectory(dir=target.parent) as folder:
        staged = Path(folder) / filename
        staged.touch(mode=0o600)
        with closing(sqlite3.connect(staged)) as db, db:
            db.execute(f"CREATE TABLE {table} ({schema})")
            try:
                with csv_file.open(encoding="utf-8-sig", newline="") as stream:
                    db.executemany(
                        f"INSERT INTO {table} VALUES ({placeholders})",
                        _records(stream, columns, restrictions),
                    )
            except (UnicodeDecodeError, csv.Error):
                raise CatalogError("Expected a well-formed UTF-8 CSV") from None
            require(db.total_changes, "CSV has no data in the configured scope")

        # Reuse the regular catalog checks, including ISO dates and dimension limits.
        staged_profile = Path(folder) / "profile.toml"
        staged_profile.write_bytes(raw)
        workspace = read_catalog(staged_profile)
        os.link(staged, target)
        return replace(workspace, database=target)
