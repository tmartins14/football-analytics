# Handoff: stage 4b, optimal width and how Canada presses

## Files added

- `ai/canada_style/`: `extract_style.py`, `export_style.py`, `data/style_detail/width.csv` and `pressing_paris.csv`, `output/style_detail.json`
- `tests/canada_style/test_style_detail.py`, `tests/canada_style/fixtures/style_detail/` (three saved text extracts,
  and `facts.csv`)
- Changed: `fifa_pdf.py` (two readers), `extract_shapes.py` (`canada_matches` split out), `export_visuals.py` (`_metadata` renamed
  `build_metadata`). The stage 3 outputs did not change.

## Commands that work (exit 0)

`uv run python -m ai.canada_style.extract_style` (the second run downloads nothing), `uv run python -m ai.canada_style.export_style`,
`make canada-test`, `make canada-answers DRY_RUN=1`, `bash scripts/check_docs.sh`, `bash scripts/check_tests.sh`

## Outputs

| Output | Rows |
|---|---|
| `data/style_detail/width.csv` | 186: 31 reports, 2 teams, 3 phases. None rejected |
| `data/style_detail/pressing_paris.csv` | 312: 26 reports, 2 teams, 6 metrics. None rejected |
| `tests/canada_style/fixtures/style_detail/facts.csv` | 260: every team in every match, 10 metrics, the Qatar match included |
| `output/style_detail.json` | 2 width sets of 3 phases, 6 test sentences, 6 rank strips (3 of 48 teams, 3 of 12) |

Every control value matches. One test exports the file again from the two CSVs and `facts.csv`, and compares everything except `run_id`
with the committed file. Others state the definition, note, source link, labels, units, sentences and metadata in full, so a changed
constant fails too. They run in `make canada-test` on a fresh clone, without the facts table.

The same readers give the facts table's value for all 60 men's numbers they share (one-off check, not a test).

## Pending

Nothing. The builder checked the width reading by eye on `2026-M073-RSA-CAN`, pages 6 and 7. The checker did the same on
`2026-M090-CAN-MAR`, page 6, and Paris `134621`, page 7. Both agree with `width.csv`.

## What the next stage would trip over

- **Changed wording or numbers fail the tests on purpose.** New wording goes into `test_style_detail.py` too. If the facts table's source
  numbers change, `facts.csv` must be saved again: one row per team and match, with the metrics in `SOURCE_METRICS`. The women's
  columns that come from `pressing_paris.csv` stay empty.
- **A failed width check removes the whole file**, pressing included. The spec says to leave out only the width section, but the
  contract needs at least one width set. This has not happened.
- **Nothing is in the facts table.** The metric IDs `derived.line_breaks_per_50_possession`,
  `derived.final_third_receptions_per_50_possession`, `derived.pressed_outside_pct`, `derived.direct_share_pct` and
  `shape_in_possession.<phase>.width_m` exist only in `style_detail.json`. Stage 4c recomputes them from the facts table and the two CSVs.
- **The Qatar match is in `width.csv`** and left out of every average, for both teams.
- **Pressed outside and direct share are pooled** over all matches, not averages of match shares. `rankStrip`'s screen-reader text
  says "Canada averaged" for them too. The component was out of scope.
- **The `rank_strips` rows have `principle: "press"`.** They are not in `rank_strips.json`, so the page passes them separately.
- **The contract has no field for text beside the pressing strips.** The page has to say these itself, from `README.md`:
  the reports don't show passing lanes, play forced to one side, or set triggers; and most teams press outside. Each row's
  `median` and `teams` back the second one. The lowest share of any team is 73% for the men and 72% for the women.
- **FIFA defines pressing direction.** "Shown outside" means forcing the player with the ball away from the centre of the pitch.
  The link is in `README.md`. "Neutral" and "from behind" are not in the share, because the reports give no totals for them.
- **The men's sentences say "without the Qatar match", the women's "At Paris 2024".** That the women's numbers predate Casey Stoney
  is only in `definition.note`, so the page's Paris 2024 label has to carry it beside the charts.
- **The phase labels end in "with the ball".** The stage 3 blocks carry no such label in their file, so the page adds "without the ball".
- **Ball recovery time has no rank strip.** Its rank, where 1st is the shortest, is only in the payoff sentence.
