# Handoff: stage 1b, Paris 2024

## Files added

- `ai/canada_style/fetch_paris.py`: downloads and reads the 26 reports, rebuilds, prints Canada's ranks
- `ai/canada_style/data/paris_2024/`: `matches.csv`, `teams.csv`, `team_metrics.csv` (committed)
- `transform/models/staging/stg_paris_*.sql` (3) and five dbt tests in `transform/tests/`
- `tests/canada_style/test_paris.py`, with text extracts of five reports in `fixtures/paris_2024/`
- `fifa_pdf.py` gained `read_match_info`, `read_key_stat`, `read_key_stat_pressures`, `extract_shape_labels`, `read_shape`

## Commands that work (all exit 0)

`make canada`, `make canada-paris` twice, `make canada-test`, `make canada-verify`, `scripts/check_docs.sh`, `scripts/check_tests.sh`. The second `make canada-paris` downloaded nothing: 26 reports already there.

## Outputs

| Output | Rows |
|---|---|
| `fct_team_match_metric`, `wc26_csv` | 11,440, unchanged: key 2,704, phase 3,536, pressure 1,872, set_play 3,328 |
| `fct_team_match_metric`, `fifa_pdf_oft24` | 1,664: key 208, phase 884, pressure 104, shape 468 |
| `rejected_rows` | 729: the 728 from stage 1, and one `unreadable_in_pdf` venue |
| `dim_match`, `dim_team`, `dim_metric` | 130 (104 + 26), 60 (48 + 12), 64 (55 + 9) |
| `output/run_manifest.json` | 73 dbt tests passed, 0 failed |

All 32 Paris metrics were read for both teams in all 26 matches, so none is left out of the ranking.

| Canada women, average of 4 matches | Value | Rank of 12 |
|---|---|---|
| High press | 5.0% | 2 |
| Counter-press | 13.75% | 6 |
| Attacking transition | 20.75% | 7 |
| Counter-attack | 1.0% | 7 |
| Goals | 1.25 | 9 |

Highest average ranks first, and ties share the better rank.

## Pending

- All 64 metric definitions, including the nine new shape ones, are blank and `pending`.

## What the next stage would trip over

- **Match IDs:** Paris matches use FIFA's report number, such as `134619`. `dim_match` has `tournament` and `tournament_year`.
- **Team names repeat:** "Canada" is both `CAN` and `CAN-W`. Join on `team_id`, never on `team_name`.
- **Filter by `source_id` or `team_set`** in every query on the facts table. It now holds both tournaments.
- **Ranks are not stored.** `rank_canada` in `fetch_paris.py` computes them for printing. Stage 3 must leave out any metric with a rejected Paris value.
- **Shape is loaded for the women only**, as `shape.<high|mid|low>.<width_m|length_m|line_height_m>`. `read_shape` was tested only on Paris 2024 reports, not on the 2026 ones stage 3 reads.
- **Forced turnovers:** the women have only `key.forced_turnovers`. The men also have `pressure.forced_turnovers`.
- **Venue is null for `134624`:** one character in the PDF can't be read.
- **`penalty_result` is null for all Paris matches.** The reports don't print shoot-outs, so nothing in the table says Canada lost to Germany on penalties.
- **Parallel downloads from FIFA's site were cut off.** One at a time worked.
- `make canada`, `make canada-paris` and `make canada-verify` rewrite committed files in `output/`.
- **Naming:** later stages use snake_case for Python functions, by Tyler's decision (see `RUN-STATE.md`). This stage's functions were renamed to match.
