# How a question becomes a report

[Quick start](../../README.md) · [Profile guide](workspaces.md) · [Tests](testing.md)

## Why rebuild the execution path

The original project explored model-driven SQL synthesis for an employee time tracker. The redesign keeps its useful interaction, revising an analysis across turns. It changes how the application decides what a number means.

| Observed in the original implementation | Design in this version |
| --- | --- |
| [The chat interface](https://github.com/noincent/chess-plus/blob/8e777c91f735e27ce6d3b179d6dfd8d8bf56a9fb/interface.py#L242-L262) picks the first generated SQL candidate for the response, independently of the result payload. | One compiler call produces the exact SQL and bindings used for the displayed rows. |
| [The HTTP path](https://github.com/noincent/chess-plus/blob/8e777c91f735e27ce6d3b179d6dfd8d8bf56a9fb/web_interface.py#L104-L143) inserts the employee ID into the question and translates generated SQL into MySQL. | Workspace profiles define the database, scope and units. The UI receives an executed answer in one dialect. |
| [The database manager](https://github.com/noincent/chess-plus/blob/8e777c91f735e27ce6d3b179d6dfd8d8bf56a9fb/src/runner/database_manager.py#L27-L67) switches a shared instance between databases. | Each request opens its own read-only connection for a specific workspace. History tokens also belong to a workspace. |

Legacy commands and the old API are separate. The new path uses no worker graph, retrieval index, second translation step, employee database or legacy environment variables.

## Data flow

```mermaid
flowchart LR
    Q[Question + parent plan] --> P[Rules or optional Ollama]
    P --> V[Validate logical plan]
    T[Saved template] --> V
    C[Operator profile] --> V
    V -->|ambiguous| A[Ask for clarification]
    V -->|valid| S[Compile SQL + bindings]
    C --> S
    S --> R[Read-only SQLite transaction]
    R --> D[Rows, totals, chart and receipt]
```

1. [Catalog](../chessplus/catalog.py) loads a trusted profile, checks the table or view, and builds vocabulary from the configured scope through the reporting date. A filter value must exist in this vocabulary.
2. [Language](../chessplus/language.py) recognizes a bounded English grammar. An explicit metric starts a fresh report. “What about billable hours?” keeps the previous grouping, period and filters. “Only for Design” replaces the team filter. “Clear filters” cannot remove the operator's scope. An ambiguous metric produces suggestions. The optional model has the same logical output type.
3. [History](../chessplus/conversation.py) maps random tokens to immutable plans. A successful query creates a child, leaving the parent available for another branch. A clarification does not advance history. Entries expire after 30 minutes and at most 256 are kept. The browser retains the latest 30 results per workspace in memory until refresh.
4. [Compiler](../chessplus/engine.py) validates every logical name, type, filter, period and ranking, including imported plans. Identifiers come from the profile. Filter values, date bounds and limits use placeholders. SQLite opens in read-only mode with query-only enabled. Source checks and report execution share a read transaction. New labels require a reload. The progress handler interrupts long SQLite work after roughly three seconds. Full source validation favors small snapshots.
5. [Result](../chessplus/static/app.js) shows the definition, scope, filters, interpretation changes, totals, table, comparison and statement. The largest movement is the greatest absolute difference between displayed group values. Ties follow display order. It is omitted for a truncated ranking. This observation cannot establish a cause.

## Date and arithmetic rules

- ISO dates are inclusive at the start and exclusive at the end. Weeks start Monday. Calendar quarters start in January, April, July and October. Dates later than the reporting day are excluded.
- For a partial period, compare the same number of elapsed days, capped at the end of the prior period. June 1–18 compares with May 1–18. A full month compares with the entire prior month. Conditional sums retain groups present on only one side with zero on the other side.
- Top N orders by current unrounded amount and breaks ties by label. Window functions calculate totals before limiting the rows. Totals use base units before conversion. Values display up to two decimals. Independent rounding can make displayed groups differ from the rounded total.
- No matching records yields an empty result. A real record with zero amount yields a row. A nonzero value with zero baseline has no percentage change.

## Reuse and verification

[Templates](../chessplus/templates.py) carry a logical plan plus the metric key, label, unit, definition, relevant dimension labels and scope. They exclude the question, SQL, physical columns, rows and totals. Filter and scope values can still be sensitive. The destination validates the plan and requires matching metadata and scope. Relative periods resolve on the destination clock. This check cannot detect a wrong column mapping or a misleading definition. Use hand-counted facts when onboarding a source.

### What replay checks

A receipt is a record of one execution. The replay command revalidates the plan and recompiles against the selected workspace. It never executes file-supplied SQL. It compares a 16-hex-digit SHA-256 fingerprint of the workspace, clock, plan, definition, grouping, filters, scope, date windows, SQL, parameters, displayed rows, totals and truncation flag. Explanatory prose, original question, planner and history are excluded.

`MATCH` means those facts agree at reporting precision. The fingerprint is unsigned and does not authenticate an author, certify the question's interpretation or prove the source was unchanged. Different underlying rows can aggregate to the same output. `CHANGED` exits 1. Invalid inputs and clarifications exit 2. For a repeatable replay preserve the snapshot, profile, clock and code version.

## Local API

Start the demo from `v2/` with `python -m chessplus serve`.

```sh
curl -s http://127.0.0.1:8765/api/workspaces
curl -s -H 'Content-Type: application/json' http://127.0.0.1:8765/api/query \
  -d '{"workspace":"studio","question":"Approved hours by project last month"}'
```

Send the response's `session` field back with the next question to refine it. Omit it to start fresh. A successful response includes `rows`, `total`, `sql`, `params`, `plan`, `changes`, `template` and `trace_id`. On `status: clarify`, show the message and suggestions. POST a JSON object containing `workspace` and a saved `template` to `/api/run` to create a fresh branch. Invalid workspace IDs return 404, stale or cross-workspace sessions 409, invalid inputs 422 and database failures 503.

### Operating boundary

Only run this service on a trusted local machine. No sign-in or tenant isolation is provided. Loopback binding and browser origin checks still allow other local processes to reach the server. Real-data mode exposes one operator-selected catalog, including example prose, visible labels and SQL details. Do not put it behind a public proxy. Use approved reporting views or redacted snapshots, and review any exports before sharing. Never load a database or configuration from an untrusted party.

## Language and reference checks

The [multilingual scanner](../chessplus/multilingual.py) recognizes catalog terms and grammatical forms in Russian and Simplified Chinese. It converts phrases to placeholders for the same planner that handles English. A source label that looks like a ranking stays a filter value. Unknown constraints trigger clarification. A translated question can follow an English result using the same session token.

The API accepts `?lang=en`, `?lang=ru` or `?lang=zh` on the catalog and both POST routes. English is the API default. Non-English queries return localized presentation fields under `display` alongside the canonical result. The browser keeps separate histories by language and workspace. Only the language preference persists across reloads. Labels from custom data remain as supplied. Operator-authored descriptions and questions outside the translation catalog require their own translations.

A [reference check](workspaces.md#add-an-independent-numerical-check) compares the complete numerical result of a known report against independent control figures. It is separate from receipt replay, which compares against a previous execution. The reference message itself is excluded from the receipt fingerprint. Recheck with the current profile before relying on a saved message.
