# Handoff: stage 2, key moments

## Files added

- `ai/canada_style/moments/`: `extract_goal_actions.py`, `key_moment.py` (the entry point), `off_ball.py`, `README.md`
- `ai/canada_style/data/goal_moments/`: `goals.csv`, `goal_actions.csv`, `goal_moments.csv` (committed)
- `transform/models/`: `stg_goals`, `stg_goal_actions`, `stg_goal_moments`, `dim_goal`, `fct_goal_action`, `fct_goal_moment`
- `transform/tests/`: `assert_goal_moment_is_the_top_gain.sql`, `full_data_goal_moments.sql`, `generic/within_range.sql`
- `tests/canada_style/`: `test_moments.py`, `test_off_ball.py`, `fixtures/goal_moments/`

## Commands that work (all exit 0)

`make canada`, `make canada-moments`, `make canada-test`, `scripts/check_docs.sh`, `scripts/check_tests.sh`.
`make canada-test` now leaves out tests marked `integration`. `check_tests.sh` runs them.

## Outputs

| Output | Rows |
|---|---|
| `output/moments.json` | 8 goals, 6 matches |
| `dim_goal`, `fct_goal_moment` | 8 each |
| `fct_goal_action` | 69 |
| `fct_team_match_metric` | 13,104, unchanged |
| `output/run_manifest.json` | 127 dbt tests passed, 0 failed |

All eight key moments match `control_values.json`. Two are close calls. Five of eight goals began from a
throw-in, corner or free kick. That is a small sample from three tournaments, so it supports no conclusion.

## Pending

- Nothing new. The 64 metric definitions are still `pending`.

## What the next stage would trip over

- **`dim_goal.match_id` is a StatsBomb ID.** It does not join to `dim_match`. `team_id` does join to `dim_team`.
- **`action_order` in `moments.json` is a position in the exported list.** In dbt, join on `event_id`.
- **The Davies move has 12 actions, and the cross is number 11.** The mockup draws five, with the cross as step 4.
- **One Davies action is a carry of zero length** (Borjan, number 6), so an arrow for it has no direction.
- **Every action is in Canada's direction of attack**, opponents' included.
- **`scorer` is `own goal` for own goals.** The last action names the opponent who scored it.
- **`minute_label` is StatsBomb's minute**, which starts at 0, so it can be one lower than a broadcast.
- **`off_ball.source` is `shot_frame` for the four 2024 goals.** Those positions are at the shot, not at the key moment.
- **`receiver_space` is null for seven goals.** Only Schmidt's pass has one (5.5 yards). Buchanan's cross and
  Lawrence's pass ended outside the camera view. The `note` says so.
- **The mockup's "about ten times the next best action" is not in `moments.json`.** `fct_goal_action.gain` has
  both numbers: 0.0785 and 0.0083, or 9.5 times.
- **The box count (three defenders, one Canada player) has no field.** Count it from `off_ball.players`.
- **StatsBomb open data also has Canada's four goals at the 2019 Women's World Cup.** The spec leaves them out, so
  never say these eight are all of Canada's goals with open data. "From 2022 to 2024" is true.
- **`make canada-moments` reads StatsBomb's `master` branch**, which is not pinned. The integration test shows if it changes.
- `sb.frames() raised` in the output is expected. The library then reads the raw file, and the 2024 matches have none.
