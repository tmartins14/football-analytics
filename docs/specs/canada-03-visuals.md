# SPEC: canada-03-visuals

Stage 3 of `canada-00-run`.

## Goal

The scorecard data, and three visuals that let a coach see each verdict before reading it.

## The visuals

| Visual | Question it answers | Build |
| --- | --- | --- |
| `rankStrip` | Where does Canada sit among all 48 teams? | New component |
| `blockShape` | How compact is Canada, and how high do they defend? | New component |
| `momentMap` | What was the key moment in this goal? | New, built on `pitch` and `freezeFrame` |

Existing components used as they are: `pitch`, `freezeFrame`, and `playAnimation` for a Play button on StatsBomb goals.

Do not add a radar chart. It hides rank and exaggerates area.

## Decisions already made

- Python computes every rank, median and label. Components only draw flat JSON.
- Canada's color comes from the site's kit system. Never use the brand rose for a team.
- Each verdict gets one visual. Anything else needs a new spec.

## Files

```
ai/canada_style/export_visuals.py      facts and moments to flat JSON
ai/canada_style/output/                scorecard.json, rank_strips.json, block_shapes.json
ai/canada_style/extract_shapes.py      reads FIFA's PDFs
libs/footballd3/components/rankStrip/    .js, .d.ts, .test.js, README.md
libs/footballd3/components/blockShape/   .js, .d.ts, .test.js, README.md
libs/footballd3/components/momentMap/    .js, .d.ts, .test.js, README.md
libs/footballd3/package.json           exports and version
```

Follow the structure and JSDoc of the nearest existing component. The docs gate fails without a README and full JSDoc.

## Part 0: scorecard.json

Follows `#/$defs/scorecard`: three rows, with a men's and a women's verdict. Python reads the ranks from the facts table and fills them into the evidence lines.

The men's text:

| Principle | Headline | Evidence |
| --- | --- | --- |
| Press | Yes, through timing rather than volume | [5]th of 48 for time in a high press, [23]rd for pressures, adjusted for possession |
| Attack quickly | Half: the breaks came, the goals didn't | [8]th for time in attacking transition, [34]th for goals |
| Stay compact | Likely, and higher up the pitch | As short as opponents in the mid block, with a line [5] m higher |

- Bracketed numbers are computed. If a computed rank differs from the control values, stop.
- "Pressures, adjusted for possession" is total pressures in a match, divided by the opponent's possession share, times 50, then averaged. Canada's value is 287.85.
- The compact row is `pending` unless the shape readings pass both checks in Part 2.
- **The women's text comes from this rule**, using Paris 2024 ranks out of 12. "Top" is 1st to 4th, "middle" is 5th to 8th, "bottom" is 9th to 12th.

| Principle | Decided by | Headline | Evidence |
| --- | --- | --- | --- |
| Press | High press rank | Top: "Yes, they pressed high". Middle: "In between". Bottom: "Not often" | [n]th of 12 for time in a high press, [n]th for counter-press |
| Attack quickly | Attacking transition rank, then goals rank | Both top: "Yes, and it paid off". Transition top only: "Half: the breaks came, the goals didn't". Otherwise: "Not clearly" | [n]th of 12 for time in attacking transition, [n]th for goals |
| Stay compact | Mid-block length against their opponents | Within 1 m or shorter: "Yes, as compact as opponents". Otherwise: "Looser than opponents" | [28] m long in the mid block, opponents [28] m |

- If stage 1b was skipped, every women's verdict is `null`.

## Part 1: rankStrip

Two sets, never mixed: men against 48 World Cup teams, women against 12 Olympic teams. One row per metric and one dot per team, placed by value. Canada is larger, colored and labelled with its rank. The mockup in `docs/specs/canada-mockup/` shows all three visuals. A tick marks the median.

Rows: high press, counter-press, attacking transition, counter-attack, goals.

The file follows `#/$defs/rank_strips`.

- Ties share the better rank.
- The match count and the excluded match appear in the caption, not only in a tooltip.
- Control values without Qatar: high press 7.25 (5th), counter-press 13.0 (6th), attacking transition 18.5 (8th), counter-attack 1.75 (14th), goals 0.75 (34th).
- Dropping that match also drops one of Qatar's own. Keep that, and note it in the README.

## Part 2: blockShape

A pitch with a box for Canada and an outlined box for its opponents. Box height on the pitch is team width, box length is team length, and its position is the defensive line height. Switch between high, mid and low block.

- `extract_shapes.py` reads the "Defensive Line Height & Team Length" page of each report with `pdfplumber` and stores the page number.
- FIFA prints three unlabelled numbers per block. The working reading is width, length, line height. Settle it without Tyler:
  1. **By rule:** the third number must fall from high to mid to low block for both teams in every match.
  2. **By eye:** the builder renders one page as an image and matches the numbers to the arrows drawn on it.
- The builder writes `block_shapes.json` once its own two checks pass. The checker then matches the numbers to the arrows on a different match's page. If it disagrees, the stage fails and the file is removed.
- If either check fails, do not write `block_shapes.json`. The page then hides the chart.
- Canada's values must match `fifa_shapes` in `control_values.json`.
- Two sets: men, over the four matches without Qatar; women, over their four Paris 2024 matches from stage 1b. Convert to a 105 × 68 m pitch and state that assumption.
- Title it "average block", because it is not a snapshot.

## Part 3: momentMap

One goal on a half pitch, in two views:

1. **The move:** numbered actions with arrows. The key moment is heavier and labelled.
2. **The key moment:** player positions, when the data has them.

- Two evidence styles, always labelled: "Event data" and "Event data with player positions".
- On a close call, highlight the runner-up more lightly and say so.
- Always show the tournament and year.
- With no off-ball data, say so. Never draw invented players.
- If a move starts in Canada's half, show the full pitch.
- Under the pitch: the template reason, how the move started, seconds in possession, and the source link.

Build and test against a fixture of Davies's 2022 goal that follows `#/$defs/goal`.

## All three

- Work at 340 px wide and in dark mode.
- Never rely on color alone; use size, outline or a label too.
- Each has a text summary for screen readers, built from its data.
- Motion respects `prefers-reduced-motion`.

## Publishing the package

The site installs `footballd3` 0.1.4 from npm, but this repo's `package.json` says 0.1.3. Confirm the latest published version, then set **0.1.5**. Tyler publishes from a real terminal because of two-factor sign-in. Every new component needs its `.d.ts`, or the site build fails.

## Out of scope

Changes to existing components, site pages (stage 5), the gallery page, and image exports.

## Verification

```bash
make canada
uv run python -m ai.canada_style.export_visuals
npx vitest run
npm pack --dry-run -w libs/footballd3
bash scripts/check_docs.sh
bash scripts/check_tests.sh
```

If the repo does not use npm workspaces, run `npm pack --dry-run` inside `libs/footballd3`.

- All exit 0, and the pack listing shows a `.js` and a `.d.ts` for each new component.
- Tests check that Canada's five control values appear in the drawn output.
- Attach screenshots at 340 px and 1,180 px, light and dark. **Tyler approves them by eye before merging.** Past checks have passed charts that were visibly wrong.

## Pull request

Branch `claude/canada-03-visuals`, with the screenshots, a list of what was not verified, and the `docs/task-history/` entry.
