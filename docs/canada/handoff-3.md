# Handoff: stage 3, visuals

## Files added

- `ai/canada_style/`: `extract_shapes.py`, `export_visuals.py`, `data/team_shapes/readings.csv` (committed)
- `libs/footballd3/components/`: `rankStrip/`, `blockShape/`, `momentMap/` (each `.js`, `.d.ts`, `.test.js`, `README.md`)
- `libs/footballd3/sample_data/canada_goal_3857281_davies.json`, copied from `moments.json`
- `libs/footballd3/package.json`: three exports, version 0.1.5. npm's latest was 0.1.4 on 2027-01-01.
- `tests/canada_style/test_visuals.py`, `docs/canada/screenshots/` (20 images, in a padded card on the page background)

## Commands that work (all exit 0)

`make canada`, `uv run python -m ai.canada_style.extract_shapes`, `uv run python -m ai.canada_style.export_visuals`,
`npx vitest run`, `npm pack --dry-run` inside `libs/footballd3` (no npm workspaces), `scripts/check_docs.sh`,
`scripts/check_tests.sh`. The label fix was checked in Chromium at every width from 276 to 1,180 px.

## Outputs

| Output | Rows |
|---|---|
| `output/scorecard.json` | 3, all `measured` |
| `output/rank_strips.json` | 10: 5 for men (48 teams each), 5 for women (12 each) |
| `output/block_shapes.json` | 2 sets of 3 blocks |
| `data/team_shapes/readings.csv` | 30: 5 men's matches, 2 teams, 3 blocks |

Women's verdicts: "Yes, they pressed high" (2nd of 12), "Not clearly" (7th, goals 9th), "Yes, as compact as opponents".

## Pending

- **Before publishing 0.1.5:** npm's 0.1.4 has dark-mode fixes that this branch lacks, in `cumulativeXtChart`,
  `goalMouthShotPanel` and `playerStatCards`. They are commits `aebc8f7` and `8696243`, on the unmerged branch
  `player-match-analysis`. Publishing from here would undo them on the site. Changing existing components is out of
  scope for stage 3, so nothing was ported.
- Tyler's approval of the screenshots (gate B), then publishing (gate C). The four `moment-map-move` images are new.
- The checker's reading of a different match's shape page. The builder used `2026-M051-SUI-CAN`, page 28.
  If it disagrees, set `EYE_CHECK_PASSED` to `False` in `extract_shapes.py` and export again. That removes
  `block_shapes.json` and marks both compact verdicts `pending`. Deleting the file alone is undone by the next export.

## What the next stage would trip over

- **Canada has no entry in the site's `lib/kits.ts`.** All three components take `teamColor`. Without it they use the
  mockup's `#C8102E`, or `#F05A50` in the dark theme, which was chosen for contrast and has no source.
- **`blockShape` and `momentMap` put the text beside the pitch on wide charts:** from 880 px of chart width, or 640 px
  for `momentMap`'s half pitch. `momentMap` then lists the steps in both views.
- **The components add no outer padding.** Mount them in a plain `div` inside the card. The default width is the
  container's `clientWidth`, which counts its padding.
- **The 340 px screenshots draw the charts at 282 px** (12 px page margin, 16 px card padding, both chosen here).
- **The components do not watch their container or the theme.** Call `update({ width })` and `update({ theme })`.
- **`rankStrip` has a `principle` option**, so the Press and Attack quickly sections can each show their own rows.
- **`metadata.excluded` is `["Canada v Qatar, 2026 World Cup"]`, not a match ID.** Captions show it only for the set
  whose `tournament` the text ends with.
- **`metadata.matches` is 8**, four for each team. Use `matches` on each row or set for captions.
- **The Davies move shows the full pitch and 12 steps**, because it starts in Canada's half. The mockup shows a half
  pitch and five steps. The key moment is step 11, not 4.
- **Under 560 px wide, `momentMap` turns the pitch** so that Canada attacks upwards.
- **The four 2024 goals have positions only at the shot.** Their second view is called "Players at the shot".
- **`momentMap` measures its labels when it draws.** If a wider font loads later, call `update()`.
- **Play gives every step the same time**, because `moments.json` has no clock for each action. The chart says so.
- **d3 tree-shaking can drop `d3-transition`**, which `freezeFrame` needs. Two components guard against it.
- The men's compact `source_url` is FIFA Training Centre's home page. No hub page for the 2026 reports was found.
