# SPEC: canada-01-facts-table

Stage 1 of `canada-00-run`.

## Goal

`make canada` loads the 2026 World Cup data into one tested dbt facts table and logs every step.

## Context

This is the first slice of the Canada project: does Canada play the way it says it wants to? Every page and every Ask the Match answer will read from this table, so it comes first.

The design was trialled in a throwaway copy of this repo on 2026-12-31. dbt Core 1.12.8 and dbt-duckdb 1.12.0 installed beside the existing dependencies, and the 241 unit tests still passed. The counts and control values below come from that trial.

Stages 1b to 5 build on this one. Do not start them here. Keep the dbt project easy to extend: new sources add their own staging models and never change the grain of `fct_team_match_metric`.

## Decisions already made

Do not reopen these.

- dbt Core 1.x with DuckDB. dbt's CLI advertises v2; stay on 1.x this week.
- Python computes, models narrate, the browser renders. **There are no AI model calls in this task.**
- Python uses snake_case, matching this repo.
- Output files follow `ai/canada_style/contracts/canada.schema.json`. Expected numbers are in `control_values.json`; tests read them from there.
- Source: `github.com/Alamyy/Worldcup26`, pinned to commit `7cc05cdc046f505939bb27f5097e22f9a2cb8a7d`. CC BY 4.0. Credit that repo and the FIFA Training Centre.

## Files

```
Makefile                          canada, canada-test, canada-verify, canada-docs targets
pyproject.toml, uv.lock           add dbt-duckdb and pdfplumber to the main dependencies
.gitignore                        add dbt target/, logs/, *.duckdb, .user.yml
ai/README.md                      add the project to the list
ai/canada_style/
  README.md
  __init__.py
  fetch.py                        download pinned CSVs, record sha256
  run_log.py                      one JSON line per step
  build.py                        fetch -> dbt build -> manifest
  fifa_pdf.py                     reads FIFA match reports; stage 1b reuses it
  verify_fifa.py                  compare the CSVs with FIFA's PDFs
  data/raw/                       ignored by git
  transform/
    dbt_project.yml, profiles.yml
    models/sources.yml
    models/staging/               one stg_ model per CSV, plus the union
    models/marts/                 dim_match, dim_team, dim_metric, fct_team_match_metric
    models/marts/schema.yml       description and tests for every column
    seeds/metric_definitions.csv
    tests/
tests/canada_style/
  fixtures/                       Canada's five matches only
  test_build.py, test_fetch.py, test_run_log.py
```

If the root already has a `Makefile`, add targets to it. Do not replace it.

## Part 1: Fetch

Download seven CSVs from `data/csv/` at the pinned commit: `matches`, `teams`, `match_teams`, `team_key_stats`, `team_phases`, `team_defensive_pressure`, `team_set_plays`.

- Save them unchanged. Record URL, sha256, bytes and fetch time in `data/raw/_sources.json`.
- If a file is already present and its hash matches, skip the download and log `skipped`.
- If a hash differs from the last recorded one, stop with a clear error.

## Part 2: Staging

Read every column as text, then cast on purpose. A failed cast must be counted, never silently dropped.

Turn all four stat files into one long shape: `match_id, team_id, metric_id, value, unit, source_page`.

| Family | From | Metric ID example | Metrics |
| --- | --- | --- | --- |
| `key` | `team_key_stats` | `key.possession` | 13 |
| `phase` | `team_phases` | `phase.out_of_possession.high_press` | 17 |
| `pressure` | `team_defensive_pressure` (wide, unpivot it) | `pressure.forced_turnovers` | 9 |
| `set_play` | `team_set_plays` | `set_play.summary.total_corners` | 16 |

Known oddities:

1. `team_key_stats` has a fake team, `CONTEST`: 104 rows of possession nobody controlled. Exclude it from the facts table. Keep it visible in a `rejected_rows` model with the reason.
2. Three key stats hold two numbers in one cell, such as `13 (4)`: attempts, total passes and defensive pressures. Leave them out of this task and list them in `rejected_rows` with the reason.
3. Phase shares do **not** add up to 100. In-possession phases average about 108 and out-of-possession about 87. Do not write a test that expects 100, and do not rescale them.

## Part 3: Marts

`fct_team_match_metric` has one row per `match_id, team_id, metric_id, source_id`:

- `value`, `unit`, `source_page` (null where the CSV has none)
- `source_id`: always `wc26_csv` in this task; stage 1b adds another
- `dim_team` has a `team_set` column, always `men` here
- `status`: always `measured` in this task; later values are `reported` and `not_measured`

`dim_metric` is built from `metric_definitions.csv`: `metric_id, label, definition, unit, principle, higher_means, definition_status`.

- `principle` is `press`, `attack_quickly`, `compact` or `context`.
- All 55 metrics need a row. Never invent a definition. Where FIFA's wording hasn't been checked, leave it blank and set `definition_status` to `pending`.

## Part 4: Tests

**Always run, including on the fixtures:**

- The grain is unique.
- `match_id`, `team_id`, `metric_id` and `value` are never null.
- Every `match_id`, `team_id` and `metric_id` exists in its dimension.
- Within each `source_id`, every metric appears for both teams in every match.
- Values with a percentage unit fall between 0 and 100.
- No `CONTEST` row reaches the facts table.

**Tagged `full_data`, run by `make canada`:**

- Rows with `source_id` `wc26_csv` total 11,440: key 2,704, phase 3,536, pressure 1,872, set_play 3,328.
- 104 matches and 48 teams.
- Canada's control values match:

| Match | Possession | High press | Total pressures | Corners |
| --- | --- | --- | --- | --- |
| `2026-M003-CAN-BIH` | 52.8 | 6 | 160 | 9 |
| `2026-M027-CAN-QAT` | 65.8 | 8 | 107 | 19 |
| `2026-M051-SUI-CAN` | 40.1 | 10 | 299 | 7 |
| `2026-M073-RSA-CAN` | 35.6 | 7 | 344 | 4 |
| `2026-M090-CAN-MAR` | 37.5 | 6 | 273 | 11 |

These prove the load matches the CSVs. They do not prove the CSVs match FIFA.

**Tagged `release`, run by `make canada-verify`:**

- Download FIFA's five match reports from the `source_url` column. Read possession, total pressures, high press and corners for both teams with `pdfplumber`, and compare them with the facts table. No one types in a number.
- Write `output/fifa_check.json`: match, team, metric, CSV value, PDF value, page and result.
- A mismatch fails the check. A value the code can't find is reported as `unreadable`, never assumed to match. If a metric is unreadable in every report, say so in the handoff.
- PDFs are kept out of git and never republished. Unit tests use short saved text extracts.

## Part 5: Run log

`run_log.py` appends one JSON line per step to `ai/canada_style/logs/<run_id>.jsonl`:

`run_id, step, commit, input_hash, rows_in, rows_out, rows_rejected, duration_ms, status, reason`

- Read row counts and test results from dbt's `run_results.json` and queries. Never hard-code them.
- On success, write `ai/canada_style/output/run_manifest.json`: run ID, commit, time, rows by family, rejected rows by reason, and tests passed, failed and skipped, source conflicts, and pending items. It follows `#/$defs/run_manifest`. Commit this file; the site will read it.
- `conflicts` lists any CSV value that differs from FIFA's PDF, with both values and links.
- On failure, log the failed test and exit non-zero. Leave the last good manifest untouched.
- Turn off dbt's anonymous usage stats in `dbt_project.yml`.

## Out of scope

- Shots, goals and player tables. The shot-outcome text is dirty and goal times sit one minute apart between files; both belong to a later task.
- StatsBomb, women's box scores, passages, embeddings, AI calls and site pages.
- Editing `.github/workflows/`, `scripts/check_docs.sh`, `scripts/check_tests.sh`, `.claude/settings.json` or `CLAUDE.md`. CI already runs pytest, so `test_build.py` runs dbt on the fixtures without a workflow change.
- Refactoring `ai/match_summary/` or `libs/`.

## Verification

From a clean clone, every command must exit 0:

```bash
uv sync --frozen
make canada
make canada        # second run skips the downloads and gives the same row counts
make canada-test
make canada-verify
bash scripts/check_docs.sh
bash scripts/check_tests.sh
```

Then prove the gate works: change one value in a temporary copy of a fixture to a percentage of 140, show `dbt build` failing, and restore it.

Show the output of every command. If one fails twice, stop and report. Do not work around it.

## Pull request

- Branch `claude/canada-01-facts-table`. The coordinator opens the PR.
- Include the verification output, a screenshot of the dbt lineage graph, and a list of anything not verified.
- Add the `docs/task-history/` entry.
- In the description, explain in five plain sentences how sources, staging, marts and tests connect, so Tyler can check his understanding of dbt.
