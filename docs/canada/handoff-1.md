# Handoff: stage 1, facts table

## Files added

- `Makefile`: `canada`, `canada-test`, `canada-verify`, `canada-docs`
- `ai/canada_style/`: `fetch.py`, `run_log.py`, `build.py`, `fifa_pdf.py`, `verify_fifa.py`, `README.md`, `transform/` (dbt project)
- `tests/canada_style/`: 18 tests; fixtures cover Canada's five matches and one short report extract
- `docs/canada/dbt-lineage-1.png`: lineage graph for the pull request
- Dependencies: `dbt-duckdb`, `pdfplumber`, and `dbt-core<2` to hold dbt on 1.x. `uv.lock` also moved pillow to 13.0.0

## Commands that work (from a clean clone, all exit 0)

`uv sync --frozen`, `make canada` twice, `make canada-test`, `make canada-verify`, `scripts/check_docs.sh`, `scripts/check_tests.sh`. The second `make canada` skipped all seven downloads.

A fixture value changed to 140% made `dbt build` exit 1 on `assert_percentages_between_0_and_100`. Restoring it returned exit 0.

## Outputs

| Output | Rows |
|---|---|
| `fct_team_match_metric` | 11,440: key 2,704, phase 3,536, pressure 1,872, set_play 3,328 |
| `rejected_rows` | 728: 104 `possession_in_contest`, 624 `two_numbers_in_one_cell`, 0 `cast_failed` |
| `dim_match`, `dim_team`, `dim_metric` | 104, 48, 55 |
| `output/run_manifest.json` (committed) | 66 dbt tests passed, 0 failed, 0 conflicts |
| `output/fifa_check.json` (committed) | 40 values: 40 match, 0 mismatch, 0 unreadable |

The database is `ai/canada_style/transform/canada.duckdb`. It is not in git.

## Pending

- All 55 metric definitions are blank and `pending`: FIFA's wording has not been checked.

## What the next stage would trip over

- `accepted_values` tests allow only `wc26_csv`, `men` and `measured`. Stage 1b must add its own values in `models/marts/schema.yml`.
- The completeness test takes each source's matches from `dim_match.source_id`, and expects every metric that source loads for both teams in all of them. A value rejected as unreadable fails it, which conflicts with 1b's reading rules. Already in RUN-STATE as a question for Tyler.
- `stg_matches`, `stg_teams` and `stg_match_teams` hard-code the men's source. `rejected_rows` names `wc26_csv` for `match_teams`.
- `rows_by_family` in the manifest sums over all sources. The `full_data` tests filter on `wc26_csv`.
- `build.py` hashes and `fetch_all` loads only the seven World Cup CSVs.
- `fifa_pdf.py` was tested only on the five 2026 reports. Its headers and title line may differ in the Paris 2024 PDFs. It has no shape reader.
- Metric IDs are slugs of the source labels: `key.xg_expected_goals`, `key.zone_4_low_speed_sprinting_20_25_km_h`.
- Forced turnovers exist twice: `key.forced_turnovers` and `pressure.forced_turnovers`.
- `source_page` is null for `key` and `phase`. Those CSVs have no page number.
- `matches.csv` has no shoot-out result for `2026-M088-AUS-EGY`, a knockout match that ended 1-1.
- After a failed build, `canada.duckdb` holds the failed data. Only the manifest is protected.
- `make canada` and `make canada-verify` rewrite committed files in `output/`: new run ID and time.
- Canada's five-match control table and the 104 and 48 counts are not in `control_values.json`. They are in `transform/tests/full_data_*.sql`, copied from the spec.
