# Connect an export

Run commands from `v2/` with Python 3.11+. All examples are synthetic. Use `local/` for private configurations, snapshots and exports. That directory is ignored by Git.

## Import a CSV without writing code

A support lead wants to compare ticket volume and missed deadlines. [The CSV](../examples/support.csv) includes two sites and notes. [The profile](../examples/support.toml) defines a row as one ticket, groups it by opening date and selects the Harbor site.

```sh
mkdir -p local/support
cp -n examples/support.toml local/support/
python3 -m chessplus import-csv local/support/support.toml examples/support.csv
python3 -m chessplus check local/support/support.toml
python3 -m chessplus ask --config local/support/support.toml \
    "Tickets by queue last month" "What about breaches?"
```

May has three Billing and two Access tickets. Each queue has one breach. The importer keeps 10 of 11 source rows across all periods and omits the note field. After installing the web dependencies, open the same snapshot with `python -m chessplus serve --config local/support/support.toml --port 8766`. Run one of the starter questions.

- Supply UTF-8 CSV with a header. Field names are case-sensitive. Mapped text must be nonempty and trimmed. Amounts and numeric flags must be signed 64-bit integers. Express currency in cents and time in minutes or seconds. Use a real date in YYYY-MM-DD form.
- The importer selects mapped columns for the visible metrics, all dimensions and the date. It discards out-of-scope rows before storage. The original CSV stays intact. A profile controls where the data goes, so read it first.
- The destination must be a new bare `.sqlite` filename next to the profile on a local filesystem supporting hard links. The importer validates a temporary database before creating the destination link. To refresh, choose a fresh directory or filename and preserve the old snapshot for replay.

## Point to an existing SQLite view

```sh
python3 -m chessplus init local/example
python3 -m chessplus check local/example/studio.toml
python3 -m chessplus ask --config local/example/studio.toml "Approved hours by team this month"
```

`init` creates all three demo profiles and databases in a new directory. Copy one TOML file into another local directory and adapt it. To use an existing database, set `database` to its relative or absolute path and skip the CSV import. Use one curated table or view. Join and deduplicate upstream. For example, joining one timesheet to three comments would triple its time.

| Setting | Meaning |
| --- | --- |
| `id`, `name`, `description`, `examples` | Stable identifier, display text and starter questions. Use only wording and example values appropriate to the visible scope. |
| `table`, `date_column`, `as_of` | Source relation, ISO reporting date column and optional unquoted TOML date. Omitting the anchor uses the local date when the profile loads. Restart the server to advance it. |
| `[dimensions.team]` | Logical key with a text `column`, human `label` and `aliases` list. Up to 200 distinct visible labels per dimension, each trimmed, case-insensitively unique and at most 100 characters. |
| `[metrics.approved_hours]` | Define `label`, `definition`, `unit`, `aliases`, a numeric `column` and optional `subtract`, positive integer `divisor` and `where` constraints. Use `count = true` for row counts instead of arithmetic. |
| `where = { status = "approved" }` | Metric-level equality conditions on physical columns. Multiple conditions are combined with AND. |
| `[ambiguous]` | Map a phrase like `hours` to a list of metric keys to ask which meaning was intended. |
| `scope = { team = "Design" }` | Mandatory exact filters on logical dimensions. Put this before the first TOML table header, or use a separate `[scope]` table. |
| `visible_metrics = ["approved_hours"]` | Optional top-level allowlist. Update example questions when restricting metrics. |

Only simple identifiers made of letters, digits and underscores are accepted, starting with a letter or underscore. Alias awkward names in a view. Use non-null numeric measures. SQLite permits real-valued measures but integer base units are preferable. No averages, automatic joins, free-form formulas or per-user permissions are inferred. Counts include duplicates.

## Before trusting a new mapping

1. Agree on what one row means, the reporting date, excluded statuses, units and scope. Compare an independently totaled sample with CHESS+ including records on date boundaries.
2. Run `check` to validate the profile, source and starter plans. Ask each starter question and verify the numbers. Review the SQL and values. A valid profile can still encode a mistaken business rule.
3. Save a template and a separate receipt. On the next snapshot use `run` for a new answer. Use `replay` with the original profile for verification. An incompatible template should be reviewed before reuse.

## Phrases for the default planner

Try “Top 3 projects by billable hours last quarter”, “Only for Design”, “Break that down by team”, “What about logged hours?”, “Compare with the previous period”, “No comparison”, “Clear filters”, “Remove limit” or “Overall total”. Months can use `2026-05` or “May 2026”. Use a fresh explicit metric question to start over. Unknown terms, multiple groupings and unsupported date comparisons can require clarification.

## Add an independent numerical check

Keep a signed-off month from a spreadsheet or a separate query as a reference. For instance, append this to the support example profile before running `check`.

```toml
[[references]]
month = 2026-05-01
metric = "tickets"
group_by = "queue"
scope = { site = "Harbor" }
unit = "tickets"
total = 5
values = { Access = 2, Billing = 3 }
```

Use the first day of a complete calendar month and amounts at reporting precision. The demo time and sales profiles include April and May figures obtained with separate SQL aggregations. Replace these before reusing the profiles for new sources. Reference figures themselves may be confidential.

`check` runs each applicable reference, exiting 1 on disagreement. When a full monthly report has a matching reference, the result includes a match or warning. It compares the unit, total and every group. Period comparisons require both months. Restricted scopes, filtered questions, rankings and partial periods cannot inherit a check for the full month. No indicator means no applicable check. A match establishes numerical agreement with the supplied figures. It cannot establish the user's intent, validate the source or certify the planner.
