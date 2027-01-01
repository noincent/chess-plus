# Reproduce the checks

From `v2/`, use Python 3.11+ with SQLite 3.25+ for window functions. No credentials, model weights or legacy packages are needed for the default path.

```sh
python3 -m chessplus evaluate
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-test.txt
python -m unittest discover -s tests -v
node --check chessplus/static/app.js
```

The [workflow](../../.github/workflows/chess-v2.yml) also exercises saving and rebinding a template, receipt replay and CSV import before installing web dependencies. Local linting is optional with `ruff check chessplus tests` and `ruff format --check chessplus tests`.

## What the evaluation scores

[The runner](../chessplus/evaluation.py) creates fresh synthetic databases and checks the last turn of each [fixed scenario](../chessplus/cases.json). It compares the metric, unit, ordered labels, values, totals, truncation and comparison fields against stored references. An unexpected early clarification, invalid plan or model transport failure fails the case. A “clarify” case checks that the planner declines, without grading its explanation. The authored set covers 14 single turns, five follow-ups and five clarification cases. HTTP, session branching, scope and import behavior are tested separately.

Reproduce one reference independently from a new demo snapshot.

```sh
python3 -m chessplus init local/reference
python3 - <<'PY'
import sqlite3
from contextlib import closing

with closing(sqlite3.connect("file:local/reference/studio.sqlite?mode=ro", uri=True)) as db:
    rows = db.execute("""
        SELECT project, SUM(minutes) / 60.0
        FROM time_entries
        WHERE status = 'approved' AND work_date LIKE '2026-05-%'
        GROUP BY project ORDER BY 2 DESC, 1 ASC
    """).fetchall()
    print(rows)
    assert sum(hours for _, hours in rows) == 1212.5
PY
```

This is a regression suite. It cannot measure accuracy in a new company. For a new deployment, ask domain owners to supply unseen questions, expected results from independent queries and examples of requests that should be declined.

## Optional browser check

With the default rules demo running on port 8765, use a second terminal in `v2/`. This requires Node, npm and an installed Chrome browser. It launches a separate headless browser and restricts test page requests to the local demo.

```sh
mkdir -p local
npm install --prefix local --ignore-scripts --no-audit --no-fund playwright-core@1.66.1
NODE_PATH="$PWD/local/node_modules" node tests/browser.cjs local/browser-receipt.json
python3 -m chessplus replay local/browser-receipt.json
```

The script exercises a clarification, a filtered comparison, chart, table and SQL views, both data exports, template reuse in another workspace and mobile navigation. It refuses to overwrite the optional output file. Replay should return `MATCH`, 286.25 versus 387.5 hours.

## Optional model planner

The [adapter](../chessplus/ollama.py) uses [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs) to propose a typed plan. The model never supplies executable SQL. A syntactically valid plan can still choose the wrong metric or omit a condition. Check the visible interpretation before acting.

With a trusted daemon at `127.0.0.1:11434`, use an already installed local model. Replace the placeholder with its actual name.

```sh
python3 -m chessplus ask --ollama YOUR_LOCAL_MODEL "Approved hours by team last month"
python3 -m chessplus evaluate --ollama YOUR_LOCAL_MODEL
```

The opt-in sends questions, vocabulary, filter labels and the previous logical plan to the daemon. Result rows and physical schema bindings are excluded. Loopback alone cannot guarantee how the daemon processes data. Review its model aliases and [disable cloud features](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features) with `OLLAMA_NO_CLOUD=1` in the daemon environment for local use. Test with synthetic data first. Model mode requires an explicit question in the web UI. The unit tests mock the provider and make no claims about a live model.

## Multilingual walkthrough

With the same synthetic server and Node setup as the browser check, run the five-step tour in three languages. Supply a new capture directory or omit it to run without saving files.

```sh
NODE_PATH="$PWD/local/node_modules" node tests/tour.cjs local/tour
for lang in en ru zh; do python3 -m chessplus replay "local/tour/$lang.json"; done
```

The test checks the active workspace, grouping, monthly checks, the 3,600-second conversion, JSON exports, mobile layout and language history. All three receipts must agree on the result fingerprint. The README animation uses eight Chrome captures from these steps, shown for three seconds each. The demo uses real queries on synthetic records. The optional Ollama path and operator-supplied profiles never auto-run the walkthrough.
