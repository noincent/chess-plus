"""Generate small fictional fixtures. Never open the original employee database."""

import shutil
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from random import Random

from .catalog import read_catalog

SCHEMAS = {
    "studio": "time_entries(work_date TEXT, project TEXT, team TEXT, minutes INTEGER, status TEXT, chargeable INTEGER)",
    "relay": "shift_log(service_day TEXT, job_title TEXT, crew TEXT, seconds_spent INTEGER, signed_off INTEGER, rate_type TEXT)",
    "retail": "purchases(placed_on TEXT, territory TEXT, source TEXT, amount_cents INTEGER, refunded_cents INTEGER)",
}


def rows(key):
    rng = Random({"studio": 901, "relay": 177, "retail": 83}[key])
    projects = ["Meridian", "Beacon", "Orchard", "Summit", "Harbor", "Cobalt"]
    teams = ["Design", "Engineering", "Operations", "Research"]
    start = date(2025, 1, 1)
    for n in range((date(2026, 6, 18) - start).days + 1):
        day = start + timedelta(days=n)
        if key == "retail":
            for _ in range(rng.randint(3, 9)):
                channel = rng.choice(["Online", "Store", "Wholesale"])
                region = rng.choice(["North", "West", "South", "East"])
                amount = rng.randrange(19, 400) * 100 + 95
                yield (
                    day.isoformat(),
                    region,
                    channel,
                    amount,
                    amount if rng.randrange(12) == 0 else 0,
                )
        elif day.weekday() < 5:
            for _ in range(22):
                project = rng.choices(projects, [25, 20, 16, 13, 8, 5])[0]
                team = rng.choice(teams)
                minutes = 15 * rng.randint(2, 23)
                approved, charge = rng.randrange(8) != 0, rng.randrange(4) != 0
                if key == "studio":
                    yield (
                        day.isoformat(),
                        project,
                        team,
                        minutes,
                        "approved" if approved else "pending",
                        int(charge),
                    )
                else:
                    yield (
                        day.isoformat(),
                        project,
                        team,
                        minutes * 60,
                        int(approved),
                        "client" if charge else "internal",
                    )


def seed(directory: Path):
    """Write a new demo folder. Refuse to reuse an existing path."""
    directory.mkdir(parents=True, exist_ok=False)
    for key, schema in SCHEMAS.items():
        config = Path(__file__).with_name("profiles") / f"{key}.toml"
        shutil.copyfile(config, directory / config.name)
        table = schema.split("(")[0]
        marks = ", ".join("?" for _ in range(schema.count(",") + 1))
        with closing(sqlite3.connect(directory / f"{key}.sqlite")) as conn, conn:
            conn.execute("CREATE TABLE " + schema)
            conn.executemany(f"INSERT INTO {table} VALUES ({marks})", rows(key))
    return [read_catalog(directory / f"{key}.toml") for key in SCHEMAS]
