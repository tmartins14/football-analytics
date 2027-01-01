# moments

What was the key moment that led to each goal? A rule answers, for eight Canada goals from the 2024 Copa
América, the 2022 World Cup and the 2023 Women's World Cup. No 2026 goal is covered, because the 2026
tournaments have no public action-by-action data. Nothing is tagged by hand.

Run `make canada-moments`. It needs the network.

| File | What it does |
|---|---|
| `extract_goal_actions.py` | Reads the goals and the on-ball actions before them, scores each action |
| `key_moment.py` | Picks the key moment, writes the reason, the CSVs and `output/moments.json` |
| `off_ball.py` | Reads player positions and measures them |

## The rule

The key moment is the action that raised Canada's chance of scoring the most in the last 20 seconds
before the goal. The chance comes from `XT_GRID` in `libs/statsbomb`.

1. A completed pass or carry scores the value where it ended minus the value where it began. A ball
   recovery or interception scores the value where the ball was won.
2. The scorer's own actions in the final two seconds don't count. Neither do ball wins after Canada's
   first shot of the possession, because those are rebounds.
3. The highest gain wins, and a tie goes to the later action.
4. If it gained less than 1.5 times the second, it is a close call and both are shown.

`make canada-moments` and `make canada` fail if the answers differ from `contracts/control_values.json`.
Don't tune the rule to fix that.

**The limit:** the rule sees the ball, not the runs, so it can miss a key off-ball movement. Say "biggest
swing before the goal". Never say the action caused the goal.

## Off the ball

| Source | When it shows | Goals |
|---|---|---|
| `360` | The start of the key moment | Four, from 2022 and 2023 |
| `shot_frame` | The shot, which is later than the key moment | Four, from 2024 |

- `opponents_goal_side`: visible opponents nearer the goal line than the ball, goalkeeper included.
- `opponents_bypassed`: those ahead of the start minus those ahead of the end. Null for a shot frame.
- `receiver_space`: yards from the end of a pass to the nearest visible opponent, at the moment the ball
  was played. Null for a carry, for a shot frame, and when the pass ended outside the camera view.
- **Only Schmidt's pass has a `receiver_space`.** Buchanan's cross and Lawrence's pass ended outside the view,
  so the nearest visible opponent would be a false answer. For Lawrence's pass it would say 27 yards.
- `teammate` in a 360 frame is relative to the player on the ball, and so are the coordinates.
  `read_frame` turns both around when an opponent has the ball.
- A shot's freeze frame leaves out the shooter, so the shooter is added and counted as visible.
- Frames don't name players. A player outside the view is unknown, not absent.

## Data notes

- Coordinates are StatsBomb's 120 x 80 yards, in Canada's direction of attack, for both teams.
- Listed actions are passes, carries, ball wins, clearances and shots. Pressures, receipts, duels and
  dribbles are left out.
- Two names are respelled: "Ismaël Koné", as in the contracts, and "Quinn", which StatsBomb repeats.
- Tests read events saved in `tests/canada_style/fixtures/goal_moments/`, cut to the seconds around each goal.
