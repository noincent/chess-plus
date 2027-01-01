# Where CHESS+ could be useful

**Start with an operations analyst who repeats a monthly review across small teams.** One team exports minutes and text statuses. The other exports seconds and sign-off flags. The analyst wants to define “approved hours” once, run the same question against both and explain why a figure changed. Today the analyst can often do this with a spreadsheet and two pivot tables. That is the first baseline to beat.

## What existing tools already do

| Alternative | When I would choose it | Design implication |
| --- | --- | --- |
| [WrenAI](https://github.com/Canner/WrenAI) | Open-source text-to-SQL, charts, dashboards and connectors for many databases. | A generic “chat with a database” pitch is weak. Concentrate on reuse across small offline snapshots. |
| [Metabase Metabot](https://www.metabase.com/docs/latest/ai/configure-metabot-context) | A team already curates and shares business context in Metabase. | Put the metric definition, date and scope next to the result. |
| [Databricks Genie](https://docs.databricks.com/aws/en/genie-agents/concepts) | An organization already runs on Databricks and wants domain experts to configure datasets and example questions. | Treat asking for clarification as a normal successful interaction. |
| [Snowflake Cortex Analyst](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-analyst-evaluations) | A Snowflake team wants to evaluate answers against verified questions and queries. | Test computed results against independent references. A syntactically valid SQL string can still mean the wrong thing. |
| [dbt Semantic Layer](https://docs.getdbt.com/docs/use-dbt-semantic-layer/dbt-sl) | A data team needs centrally modeled metrics across joined relations. | Keep CHESS+ to one curated relation per profile. Model joins upstream when needed. |

These are comparisons of documented capabilities. No head-to-head benchmark or customer adoption study has been performed.

## The bet and a way to disprove it

The part worth testing is a **portable monthly report**. Share a small logical template without any result rows. Run it locally on another approved export. Keep the receipt beside each report. If two snapshots represent the same underlying facts, independent mappings should agree. The [schema-equivalence test](../tests/test_engine.py) checks this with hand-countable records. The demo datasets intentionally contain different facts.

Three tests would tell us whether to continue.

1. **Onboarding.** Give an analyst two redacted exports and the same definitions. Compare time to a correct first report, including mapping effort, against their current spreadsheet or SQL. Record where they need engineering help.
2. **Trust.** Collect unseen questions before adjusting aliases. Have the report owner independently label expected results and ambiguous cases. Track correct answers, useful clarifications and confidently wrong results separately. Include fiscal periods, missing days and approval changes.
3. **Repeat use.** On the next reporting cycle, time the refresh and ask someone else to reconstruct one disputed number from a receipt. If colleagues cannot explain a difference, or reuse saves no work, fix that before adding a connector or a larger model.

The present tradeoffs are real. Operators must define profiles. Inputs need clean, low-cardinality dimensions. The language is limited. SQLite scans and a single-user process are appropriate for small snapshots. Enterprise identity, live warehouses, unrestricted analysis and collaborative dashboards belong outside this prototype.

## Ideas adopted in this version

The reference indicator takes inspiration from [Genie trusted assets](https://docs.databricks.com/aws/en/genie-agents/concepts) and [Cortex Analyst evaluations](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-analyst-evaluations). CHESS+ checks complete monthly aggregates against independent values in the operator's profile. The label only describes the observed numerical match. Restricting a report to a team removes the full-company indicator. Equivalent questions in different languages are checked against the same figures. The implementation is independent of those products.
