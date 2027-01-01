---
title: Canada stage 1, the facts table
status: done
started: 2026-12-31
completed: 2026-12-31
repo: football-analytics
area: ai/canada_style
related_prs: []
related_docs: [docs/specs/canada-01-facts-table.md, docs/canada/handoff-1.md, ai/canada_style/README.md]
tags: [canada, dbt, duckdb, world-cup-2026]
---

# Canada stage 1, the facts table

## Summary

`make canada` now loads the 2026 World Cup team stats into one tested dbt table, `fct_team_match_metric`, and logs every step. It holds 11,440 facts from 104 matches, and another 728 source rows are kept in `rejected_rows` with a reason. `make canada-verify` read 40 values from FIFA's own PDFs for Canada's five matches, and all 40 matched. This is the first stage of the Canada project, and every later stage reads from this table.

## Context

The Canada project asks whether Canada plays the way it says it wants to. Its page and its Ask the Match answers need one trusted set of numbers, so the table came first. The repo had no dbt project and no Makefile before this.

## What was done

- Fetch: seven CSVs from `Alamyy/Worldcup26` at a pinned commit, with sha256 recorded. A changed hash stops the run.
- dbt project on DuckDB: staging, marts, a seed of 55 metrics, and tests in three groups (always, `full_data`, `release`).
- Run log and a manifest checked against `contracts/canada.schema.json`.
- A FIFA PDF reader that reports a missing or repeated value as `unreadable` instead of guessing.
- 18 unit tests, including real dbt builds on Canada's five matches.

How the dbt parts connect:

1. Sources are the seven raw CSVs, declared in `models/sources.yml` and read as plain text.
2. Staging models clean one CSV each, turn text into numbers, and reshape the four stat files into one long table where each row is kept or given a reason for rejection.
3. Marts are the tables people use: the facts table holds the kept rows, the dimension tables describe matches, teams and metrics, and `rejected_rows` holds the rest.
4. Tests are queries that look for bad rows, so a test passes when it finds none.
5. `dbt build` runs all of this in dependency order and stops with an error if a test fails, so a bad number never reaches the manifest.

## Key decisions

- A row that fails a cast is moved to `rejected_rows`, and the completeness test then fails the build. It is counted and it is loud.
- Compound cells such as `13 (4)` are rejected by their shape, not by a list of metric names.
- Unreadable PDF values do not fail `make canada-verify`. They are printed and listed as pending in the manifest.
- `dbt-core<2` is pinned directly, because `dbt-duckdb` alone would allow a move to v2.

## Outcome

Shipped on `claude/canada-01-facts-table`. Still open: all 55 metric definitions are `pending` until FIFA's wording is checked. The FIFA comparison covers four metrics in five matches, not the whole table.

## Where to look for more

- Spec: `docs/specs/canada-01-facts-table.md`
- Code and data notes: `ai/canada_style/README.md`
- Notes for the next stage: `docs/canada/handoff-1.md`
