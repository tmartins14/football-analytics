# SPEC: canada-04b-width-and-press

Stage 4b of `canada-00-run`. Runs after stage 4 is finished and before stage 5.

## Goal

Two additions to the page, both read by code from FIFA's match reports:

1. **Optimal width:** does Canada's shape with the ball fit the principle its coaches describe?
2. **How Canada presses:** which way they push opponents, how long each pressure lasts, and how often it is direct. Today the page only says how much they press.

## What optimal width means here

**Definition:** with the ball, Canada spreads only as wide as it needs to move forward and hurt the opponent. Otherwise players stay close together, so they can win the ball back quickly if they lose it.

Where each part comes from:

| Part | Source | Status |
| --- | --- | --- |
| The principle | Kenneth Heiner-Møller, in `tsn-style-02` | Stated directly |
| Compact players are better placed to win the ball back | TSN's report, same passage | Stated directly |
| Width is useful when it pulls opponents out of position | Casey Stoney, in `tsn-stoney-clinical` | Our interpretation |
| A narrow shape sets up the press that follows | Jesse Marsch, in `tsn-style-04` | Our interpretation |

- The page credits the principle to Heiner-Møller only. It never says that Marsch or Stoney defined optimal width.
- None of them gives a width in metres. The page shows no target width and never calls a width "optimal".
- This is the shape **with** the ball. The existing `blockShape` chart is the shape **without** it. Every label says which one it is.

## Decisions already made

- The three tests below are ours, not Canada Soccer's. The page says so.
- Men are compared with the 48 teams of the 2026 World Cup, women with the 12 teams of Paris 2024. Never with each other.
- Canada v Qatar is left out for both teams, as everywhere else.
- No new chart components, so no new `footballd3` release. `comparisonBars` shows width and `rankStrip` shows ranks.
- **Ask the Match does not change.** Its prompts are frozen and its holdouts are used. Its saved answers depend on the list of metrics in the facts table, so this stage adds no metric and no row to that table.

## Files

```
ai/canada_style/fifa_pdf.py                  add readers for the two pages below
ai/canada_style/extract_style.py             reads the reports, writes the two CSVs
ai/canada_style/data/style_detail/           width.csv, pressing_paris.csv, committed
ai/canada_style/export_style.py              facts and CSVs to style_detail.json
ai/canada_style/output/style_detail.json
ai/canada_style/contracts/                   locked; `style_detail` and the control values are already there
tests/canada_style/test_style_detail.py      saved text extracts, no network
```

## Part 1: read the reports

**Width.** From "In Possession Line Height & Team Length", for Build Up Low, Build Up Mid and Final Third. Read both teams in Canada's five men's reports and in all 26 Paris 2024 reports, with the page number.

FIFA prints three unlabelled numbers per phase. The working reading, from left to right in each phase, is length, width, line height. Settle it as stage 3 did:

1. **By rule:** the line height must rise from Build Up Low to Build Up Mid to Final Third, for both teams in every report.
2. **By eye:** the builder renders one page and matches the numbers to the arrows. The checker does the same with a different match.

If either check fails, leave out the width section and say so in the handoff.

**Pressing, women only.** From "Defensive Pressure" in all 26 Paris 2024 reports: pressing direction inside and outside, average pressure duration, and ball recovery time. From "Key Statistics": completed line breaks and receptions in the final third. The men's values for all of these are already in the facts table.

If a value can't be read, record it as rejected with the reason. Never guess. A metric is ranked only if it was read for every team in every match.

## Part 2: the measures

Each measure is worked out over Canada's four matches, and over all of each other team's matches.

| Measure | Calculation |
| --- | --- |
| Width, by phase | Average of the match widths, for Canada and for its opponents in the same matches |
| Line breaks, adjusted | Completed line breaks in a match, divided by the team's own possession share, times 50, then averaged |
| Final-third receptions, adjusted | The same calculation |
| Pressed outside | All outside presses, divided by all inside and outside presses |
| Direct share | All direct pressures, divided by all total pressures |
| Pressure duration, ball recovery time | Average of the match values |

Ties share the better rank. Rank 1 is the highest number, except for ball recovery time, where rank 1 is the shortest. The label says so.

## Part 3: the three width tests

| Test | Question | Evidence | Rule |
| --- | --- | --- | --- |
| Narrow | Is Canada narrower than its opponents? | Width in each phase | 1 m or more narrower: "narrower". Within 1 m: "about the same". Otherwise: "wider" |
| Enough | Do they still get forward? | Adjusted line breaks and final-third receptions | Top, middle or bottom third of the teams |
| Payoff | Do they win the ball back quickly? | Ball recovery time, and time in a counter-press | Top, middle or bottom third of the teams |

- Python writes one fixed sentence per test from these rules. There is no overall verdict.
- The 1 m limit is the one stage 3 uses for the mid block. The first-pass numbers below had been seen when these rules were written, and the README says so.

## Part 4: how Canada presses

Three rows for `rankStrip`, for each team: pressed outside, direct share and pressure duration.

- Say what is ordinary as plainly as what stands out. Most teams press outside, so a high share is not a Canadian trait by itself.
- "Pressed outside" means what FIFA means by it. Before writing the label, find FIFA's definition of pressing direction. If there is none, use FIFA's own label and say that it is undefined.
- Say that the reports don't show whether Canada cut passing lanes, forced play to one side of the pitch, or used set triggers.
- Do not fill that gap with StatsBomb's player positions. They are from before Marsch and Stoney.

## Output

`style_detail.json` follows `#/$defs/style_detail`:

- `width`: up to two sets, one per team, each with three phases, Canada's and the opponents' average width, and a label
- `tests`: three sentences per team, with the metric IDs behind them
- `rank_strips`: rows in the existing `rank_strips` shape, so `rankStrip` draws them unchanged
- `definition`: the definition text, its source link, and the note that the tests are ours
- `metadata`: the existing definition

## Control values

From a first pass on 2027-01-02, not yet checked by anyone else. They are also in `style_detail` in `control_values.json`. If a computed value differs, stop.

| Width with the ball, m | Men | Opponents | Women | Opponents |
| --- | --- | --- | --- | --- |
| Build Up Low | 50.0 | 54.75 | 50.0 | 51.75 |
| Build Up Mid | 51.25 | 51.75 | 50.0 | 50.25 |
| Final Third | 39.75 | 41.25 | 41.25 | 39.5 |

| Measure | Men | Rank of 48 | Women | Rank of 12 |
| --- | --- | --- | --- | --- |
| Line breaks, adjusted | 101.43 | 26 | 121.87 | 4 |
| Final-third receptions, adjusted | 145.29 | 11 | 144.52 | 3 |
| Ball recovery time, s (1 is shortest) | 14.5 | 11 | 10.62 | 5 |
| Pressed outside | 81.33% | 9 | 77.73% | 7 |
| Direct share | 18.68% | 8 | 25.42% | 8 |
| Pressure duration, s | 1.42 | 48 | 1.75 | 5 |

## What the page must not claim

- That Canada's width was optimal, or that being narrow caused a recovery or a goal. FIFA gives an average per phase, not the width when the ball was lost.
- That four matches prove a style.
- That the women's numbers describe Stoney's team. They are from Paris 2024, before she started.
- Where the men's width ranks among 48 teams. Only Canada's reports were read.

## Out of scope

Changes to Ask the Match, new chart components, the other World Cup reports, passing lanes, player numbers, and the scorecard's three verdicts.

## Verification

```bash
uv run python -m ai.canada_style.extract_style
uv run python -m ai.canada_style.export_style
make canada-test
make canada-answers DRY_RUN=1
bash scripts/check_docs.sh
bash scripts/check_tests.sh
```

- All exit 0, and a second `extract_style` downloads nothing.
- `style_detail.json` is valid against the schema, and tests compare it with the control values.
- The facts table has the same metrics and row counts as before, and the saved answers still match their cache keys.
- The checker compares ten values with the PDF pages, five per team.

## Pull request

Branch `claude/canada-04b-width-and-press`, based on stage 4, with a list of what was not verified and the `docs/task-history/` entry.
