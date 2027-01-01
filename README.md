# CHESS+ · Ask about a report, then check the numbers

English · [Русский](v2/docs/ru.md) · [简体中文](v2/docs/zh.md) · [24-second demo](v2/docs/demo.gif)

A project lead asks **“How many approved hours did we record last month?”** A second team tracks the same work in seconds, uses different column names and records approval as a flag. Can they run the same report and check the answer?

CHESS+ turns a question into a small reporting plan. Each workspace maps that plan to its own SQLite table or view. Inspect the executed SQL, refine a result, save a reusable template or export a receipt to check later. The offline planner understands a limited set of English, Russian and Simplified Chinese phrases. A local model is optional.

![Live workbench captures showing a team breakdown, comparison, template reuse, SQL and localized reports.](v2/docs/demo.gif)

[Static screenshot](v2/docs/workbench.png) · [What the checks mean](v2/docs/workspaces.md#add-an-independent-numerical-check) · [Design decisions](v2/docs/design.md)

## Try it in a terminal

Use Python 3.11+ with SQLite window functions. The CLI uses the standard library. Start in the repository root and stay in `v2` for all commands below.

```sh
cd v2
python3 -m chessplus ask "Show approved hours by project last month" \
    "Break that down by team" "Compare with the previous period"
```

The demo fixes today at June 18, 2026. Atlas shows **1,212.5 hours** in May versus **1,296** in April. Design fell by 101.25 hours. Engineering and Research both grew, so the total fell by only 83.5. These are synthetic timesheets. The first three steps of the guided demo use this conversation.

## Open the workbench

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-web.txt
python -m chessplus serve
```

With the server running, start the five-step walkthrough in [English](http://127.0.0.1:8765/?demo=1&lang=en), [Русский](http://127.0.0.1:8765/?demo=1&lang=ru) or [简体中文](http://127.0.0.1:8765/?demo=1&lang=zh). Each step uses the regular query and template APIs on synthetic data. The last step exposes the conversion from seconds to hours. The recording above uses actual browser captures.

To explore independently, open [the workbench](http://127.0.0.1:8765/). The first result uses the Atlas demo. Choose **New analysis** and ask “Hours by project last month”. Pick **Approved hours**, then **Only for Design**. Open **SQL** to check the actual statement and bound values. Choose any earlier question to branch from that result.

Try **Export → Save template**, switch to **Relay Works**, then choose **Load template**. Relay applies its own mappings and returns 315.25 hours for Design, compared with Atlas's 286.25. Switch to **Northline Goods** to try “Net sales by region last month”. The hours template will be rejected there.

## One question in three languages

| Language | Question | Follow-up |
| --- | --- | --- |
| English | Show approved hours by project last month | Only for Design |
| Русский | Покажи утверждённые часы по проектам за прошлый месяц | Только для отдела дизайна |
| 简体中文 | 按项目显示上个月已批准的工时 | 只看设计团队 |

The sample's monthly reference checks every group and the total. Adding the Design filter removes the indicator because the full-company check no longer applies. The interface language changes labels and formatting. A receipt keeps the underlying plan, SQL, parameters and values consistent across languages.

## Two kinds of reuse

A **template** carries the business definition and plan without SQL or result rows. A **receipt** contains the question, plan, executed SQL, bindings and results. Keep both private if their labels, filters or contents are sensitive. Each save requires a fresh path.

```sh
mkdir -p local
python3 -m chessplus ask "Approved hours by project last month" --save-template local/monthly.json
python3 -m chessplus run local/monthly.json --workspace relay --save local/relay.json
python3 -m chessplus replay local/relay.json
```

The last command should say `MATCH` and report 1,258.75 hours. Replay recompiles the plan and compares the results. An edited SQL string in a receipt is never executed. See [what a match establishes](v2/docs/design.md#what-replay-checks).

## Use another business workflow

[Import the support CSV or connect a SQLite view](v2/docs/workspaces.md). The example scopes a shared export to one site, omits the free-text notes and counts tickets that missed a service deadline. It needs one profile and no Python changes.

| Workspace | A question to try | How it is computed |
| --- | --- | --- |
| [Atlas Studio](v2/chessplus/profiles/studio.toml) | Approved hours by project last month | Approved minutes ÷ 60 |
| [Relay Works](v2/chessplus/profiles/relay.toml) | Same question | Signed-off seconds ÷ 3,600 |
| [Northline Goods](v2/chessplus/profiles/retail.toml) | Net sales by region last month | Order cents less refunds, divided by 100 |
| [Support CSV](v2/examples/support.toml) | Breaches by queue last month | Count of flagged tickets by opening date |

## Scope and evidence

This is a single-operator local prototype for small, curated exports. It supports one additive metric, one grouping, exact filters, date periods, rankings and previous-period comparisons. The operator defines the data grain and business rules. There is no multi-user authorization, arbitrary join discovery or guarantee that a valid plan captures a person's intent.

```sh
python3 -m chessplus evaluate
# In the virtual environment, for API and integration tests
python -m pip install -r requirements-test.txt
python -m unittest discover -s tests -v
```

The [24 authored regressions](v2/chessplus/cases.json) cover 14 single questions, five conversations and five clarification cases. They measure behavior on fixed examples. [Multilingual tests](v2/tests/test_multilingual.py) compare plans across all sample workflows and [presentation tests](v2/tests/test_presentation.py) check that localization leaves the executable report intact. The [compiler tests](v2/tests/test_engine.py) also load identical facts into two schemas to check for unit and approval errors. There is no claim of accuracy on unseen data or live model performance.

[Architecture and API](v2/docs/design.md) · [Onboarding and examples](v2/docs/workspaces.md) · [Alternatives and tradeoffs](v2/docs/alternatives.md) · [Testing and optional Ollama](v2/docs/testing.md)

## History and attribution

The [original CHESS+](https://github.com/noincent/chess-plus/blob/8e777c91f735e27ce6d3b179d6dfd8d8bf56a9fb/README.md) extended the CHESS research framework with conversational context, a web interface and SQL translation. Those sources remain in the repository. The AI-assisted reporting rebuild under `v2/` is a separate implementation with its own setup. It imports no legacy code or data. Its evaluation is unrelated to the original research benchmark.

The repository retains the [Apache 2.0 license](LICENSE). Credit the original [CHESS paper](https://arxiv.org/abs/2405.16755) and this repository when building on that work.

```bibtex
@article{talaei2024chess,
  title={CHESS: Contextual Harnessing for Efficient SQL Synthesis},
  author={Talaei, Shayan and Pourreza, Mohammadreza and Chang, Yu-Chen and Mirhoseini, Azalia and Saberi, Amin},
  journal={arXiv preprint arXiv:2405.16755},
  year={2024}
}
```
