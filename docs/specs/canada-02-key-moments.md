# SPEC: canada-02-key-moments

Stage 2 of `canada-00-run`.

## Goal

For each Canada goal with open event data, answer "What was the key moment that led to it?" automatically, with the actions, the off-ball picture and a source.

## Scope

**No data, no analysis.** Nothing is tagged by hand or taken from video. The 2026 tournaments have no public action-by-action data, so their goals are not covered. StatsBomb open data covers eight Canada goals:

| Match | ID | Goal | Off-ball data |
| --- | --- | --- | --- |
| Peru, Copa América 2024 | 3939978 | David 73' | At the shot |
| Venezuela, Copa América 2024 | 3942229 | Shaffelburg 12' | At the shot |
| Uruguay, Copa América 2024 | 3943076 | Koné 21', David 79' | At the shot |
| Croatia, World Cup 2022 | 3857281 | Davies 1' | 360 frames |
| Morocco, World Cup 2022 | 3857276 | Aguerd own goal 39' | 360 frames |
| Republic of Ireland, Women's World Cup 2023 | 3893807 | Connolly own goal 49', Leon 52' | 360 frames |

Minutes are StatsBomb's `minute` field. Always show the tournament and year, so nobody reads these as 2026 goals.

## The rule

The key moment is the action that raised Canada's chance of scoring the most in the last 20 seconds before the goal.

1. Take events from the same period in the 20 seconds before the goal, across possessions.
2. Score each Canada action with the repo's `XT_GRID`:
   - completed pass or carry: value at the end minus value at the start
   - ball recovery or interception: value where the ball was won
3. Ignore the scorer's own actions in the final two seconds.
4. Ignore ball wins after Canada's first shot of the move. These are rebounds.
5. Shots are never key moments. Actions that gain nothing are dropped.
6. Highest gain wins. Ties go to the later action.
7. If the top gain is less than 1.5 times the second, mark it a **close call** and show both.

Why steps 3 and 4 exist: without them, 12 of 27 test goals picked something within a second of the shot, mostly rebounds and final touches.

Expected result, tested on 2026-12-31 and stored in `control_values.json`:

| Goal | Key moment | Close call |
| --- | --- | --- |
| David v Peru | Larin wins the ball | Yes, with Larin's pass |
| Shaffelburg v Venezuela | Johnston's throw-in | No |
| Koné v Uruguay | Shaffelburg's corner | No |
| David v Uruguay | Koné's carry | No |
| Davies v Croatia | Buchanan's cross | No |
| Own goal v Morocco | Buchanan's carry | Yes, with Adekugbe's carry |
| Own goal v Ireland | Lawrence's pass | No |
| Leon v Ireland | Schmidt's pass | No |

If the build gives a different answer, stop and report. Do not tune the rule.

## Wording

- Say "biggest swing before the goal". Never say it "caused" the goal.
- Python writes the reason from a template, such as: "Buchanan's cross raised Canada's chance of scoring more than any other action in the 20 seconds before the goal." No model writes it.
- State the limit beside the section: the rule sees the ball, not the runs, so it can miss a key off-ball movement.

## Files

```
ai/canada_style/moments/
  README.md
  extract_goal_actions.py
  key_moment.py
  off_ball.py
ai/canada_style/transform/       staging, dim_goal, fct_goal_action, fct_goal_moment
ai/canada_style/output/moments.json
tests/canada_style/              test_moments.py, test_off_ball.py
```

Reuse `libs/statsbomb` (`XT_GRID`, `load_360_frames`, name lookups). Do not modify it. If the 360 loader fails, read the raw JSON from the StatsBomb open-data repo.

## Off-ball

From the 360 frame at the key moment, compute:

- opponents between the ball and the goal
- opponents taken out by a pass or carry: goal-side of the start minus goal-side of the end
- distance from the end of the pass to the nearest opponent
- players visible, out of 22

Rules:

- `teammate` is relative to the player on the ball. An earlier extractor got this wrong.
- When an opponent is on the ball, flip the coordinates into Canada's direction of attack.
- Frames do not name players. Never attach a name to an off-ball dot.
- Always show the visible count. A player outside the camera view is unknown, not absent.
- With no 360 frame at the key moment, use the shot's own freeze frame and label it "at the shot". With neither, use `not_available`.

## Also record

- `start_type` from StatsBomb's play pattern: open play, throw-in, corner, free kick or goalkeeper.
- `seconds_in_possession`: from the first event of Canada's possession to the goal.

Report how many of the eight began from a throw-in, corner or free kick. The trial found five. It is a small sample from three tournaments, so describe it and draw no conclusion.

## Output

`moments.json` follows `#/$defs/moments`. Export the window's actions, at most the last 12, renumbered. If the key moment falls earlier than those, start from it and drop the shortest carries.

## Tests

- Eight goals: 4, 2 and 2 by tournament.
- The key moments match `control_values.json`.
- Davies's goal: the cross runs from (98.2, 67.0) to (109.6, 36.4), with 15 players visible.
- A made-up frame with an opponent on the ball proves the team flip and the coordinate flip.
- Every coordinate is on the pitch, and every category is in the fixed list.
- Unit tests use saved fixtures. Live downloads are marked `integration`.

## Out of scope

Video, hand tagging, 2026 goals, goals conceded, other teams, model-written text, changes to `libs/`, and site pages.

## Verification

```bash
make canada
make canada-moments
make canada-test
bash scripts/check_docs.sh
bash scripts/check_tests.sh
```

All exit 0. Show the output, then list what was not verified.
