# canada_style

Does Canada play the way it says it wants to? This project loads match data into
one tested facts table. Anything built on top reads its numbers from there.

The specs are `docs/specs/canada-*.md`. The data contracts are in `contracts/`.

## Commands

Run these from the repo root.

| Command | What it does |
|---|---|
| `make canada` | Downloads the CSVs, builds and tests the facts table, writes `output/run_manifest.json` |
| `make canada-paris` | Downloads FIFA's 26 reports for the women's Paris 2024 tournament (about 120 MB, once), reads them into `data/paris_2024/`, rebuilds the facts table and prints Canada's ranks |
| `make canada-moments` | Downloads the eight goals from StatsBomb open data, picks each key moment, rebuilds the tables and writes `output/moments.json` |
| `uv run python -m ai.canada_style.extract_shapes` | Reads the team shape page in FIFA's reports for Canada's five men's matches into `data/team_shapes/readings.csv`, with page numbers. Run `make canada` first |
| `uv run python -m ai.canada_style.export_visuals` | Writes `output/scorecard.json`, `output/rank_strips.json` and `output/block_shapes.json`. Run `make canada` first |
| `uv run python -m ai.canada_style.extract_style` | Reads width with the ball, and how the women's teams pressed, from 31 of FIFA's reports into `data/style_detail/`. Run `make canada` first |
| `uv run python -m ai.canada_style.export_style` | Writes `output/style_detail.json`. Run `make canada` and `extract_style` first |
| `make canada-answers` | Answers the evaluation questions with Claude, under a daily cap. Needs gate A. `DRY_RUN=1` only prints the estimate. See [`ask/README.md`](ask/README.md) |
| `make canada-test` | Runs the unit tests on small fixtures, with no network |
| `make canada-verify` | Compares four metrics with FIFA's PDFs, writes `output/fifa_check.json` and updates the manifest. Run `make canada` first |
| `make canada-docs` | Builds the dbt docs site from the last run, including the lineage graph |

To query the table:

```bash
uv run python -c "import duckdb; print(duckdb.connect('ai/canada_style/transform/canada.duckdb', read_only=True).sql('from fct_team_match_metric limit 5'))"
```

## How it fits together

```
fetch.py            7 CSVs at a pinned commit      -> data/raw/ (not in git)
fetch_paris.py      FIFA's Paris 2024 PDFs       -> data/raw/paris_2024/ (not in git), then
                    read by fifa_pdf.py        -> data/paris_2024/*.csv (in git)
moments/            StatsBomb open data          -> data/goal_moments/*.csv (in git), output/moments.json
extract_shapes.py   FIFA's men's reports         -> data/team_shapes/readings.csv (in git)
extract_style.py    FIFA's reports, both teams   -> data/style_detail/width.csv, pressing_paris.csv (in git)
export_style.py     facts table and those CSVs   -> output/style_detail.json
export_visuals.py   facts table and shapes       -> output/scorecard.json, rank_strips.json, block_shapes.json
transform/staging   read as text, cast, long shape -> stg_team_metrics, with a reject_reason
transform/marts     dim_match, dim_team, dim_metric, fct_team_match_metric, rejected_rows,
                    dim_goal, fct_goal_action, fct_goal_moment
build.py            runs the steps above           -> logs/<run_id>.jsonl, output/run_manifest.json
verify_fifa.py      reads FIFA's PDFs (fifa_pdf.py) -> output/fifa_check.json
ask/                library and facts table       -> ask/cache/ (in git), ask/EVAL.md, output/answers.json
```

- **The grain** of `fct_team_match_metric` is one row per `match_id, team_id, metric_id, source_id`.
  A new source adds a staging model and an entry in `stg_team_metrics.sql`. It never changes the grain.
- **Metric IDs** are made from the source's own labels, such as `phase.out_of_possession.counter_press`.
  `transform/seeds/metric_definitions.csv` needs a row for each one.
- **`make canada` loads everything.** It reads the committed Paris 2024 and goal CSVs, so it needs no PDFs
  and no StatsBomb download.
- **If a build fails**, the last good manifest stays in place. `canada.duckdb` does not: it holds the
  failed build until `make canada` passes again.
- **If a download's hash changes**, the run stops. Delete `data/raw/` to accept the new file.

## Test tags

| Tag | Run by | Checks |
|---|---|---|
| none | every build, including the fixtures | Grain, nulls, keys, both teams present, percentages, no `CONTEST`, goals equal the score, line height falls from high to low block, men and women kept apart, each key moment is the top gain |
| `full_data` | `make canada`, `make canada-paris`, `make canada-moments` | Row, match and team counts, and Canada's control values, for both tournaments, and the eight key moments |
| `release` | `make canada-verify` | Values read from FIFA's PDFs equal the facts table |

## Women: Paris 2024

`source_id` is `fifa_pdf_oft24`. Team IDs end in `-W`, so Canada is `CAN-W`. Two limits always travel
with these numbers:

- They predate head coach Casey Stoney, who started in 2025.
- They are ranked only against the other 11 teams at Paris 2024, never against the men's World Cup.

How they are read:

- `match_id` is FIFA's report number, such as `134619`.
- Loaded: 17 phases, four key stats, total and direct pressures, and nine shape numbers
  (`shape.<block>.<width_m|length_m|line_height_m>`). The reports have no xG. Corners are skipped because
  the total is not clearly labelled.
- Shape comes from where each number sits on the pitch drawing: width above the team, length to its
  left, line height to its right.
- A number that is missing, or printed twice, is left empty and goes to `rejected_rows` as
  `unreadable_in_pdf`. A metric with any such gap is not ranked. There are none today.
- One venue is blank: report 134624 has a character in the stadium name that can't be read.
- Shoot-outs are not in the reports, so `penalty_result` is null for these matches.

## Team shapes

FIFA prints three unlabelled numbers per block. They are read as width, length and line height,
in metres. Two checks settle it, and `extract_shapes.py` records both:

- **By rule:** the line height falls from high to mid to low block, for both teams in every match.
- **By eye:** the arrows drawn on page 28 of `2026-M051-SUI-CAN` match the numbers.

If either fails, the export removes `block_shapes.json` and marks the "Stay compact" verdicts as `pending`.
If someone finds the reading is wrong, set `EYE_CHECK_PASSED` to `False` and export again.

## Optimal width and how Canada presses

`style_detail.json` covers Canada's shape **with** the ball. `block_shapes.json` is the shape **without** it.

**The principle** is Kenneth Heiner-Møller's, as reported by TSN. He gives no width in metres, so nothing here
calls a width optimal. Two links are our interpretation, and the page does not credit them to anyone: width
helps when it pulls opponents out of position (from Casey Stoney's words), and a narrow shape sets up the
press that follows (from Jesse Marsch's).

**The three tests are ours, not Canada Soccer's.** Python writes one fixed sentence for each, and there is no
overall verdict.

| Test | Rule |
|---|---|
| Narrow | 1 m or more narrower than opponents in the same matches is "narrower", within 1 m is "about the same", the rest is "wider" |
| Enough | Third of the teams for completed line breaks and final-third receptions, both adjusted to 50% possession |
| Payoff | Third of the teams for ball recovery time (1st is the shortest) and time in a counter-press |

- The 1 m limit is the one the mid block uses. First-pass numbers had been seen when these rules were written.
- The reading of FIFA's three numbers per phase is settled as for the blocks. The line height rises from Build
  Up Low to Build Up Mid to Final Third for both teams in all 31 reports, and the arrows on pages 6 and 7 of
  `2026-M073-RSA-CAN` match. If either check fails, the export removes `style_detail.json`.
- **Shares are pooled**, all presses together. Widths, durations and adjusted numbers are averages per match.

**Pressing direction** is defined in
[FIFA's Football Language](https://www.fifatrainingcentre.com/en/resources-tools/football-language/out-of-possession/defensive-pressure/pressing/pressing-direction/index.php).
"Shown outside" is a deliberate attempt to force the player with the ball away from the centre of the pitch.
FIFA also has "neutral" and "from behind". The reports give no totals for those two, so "Pressed outside" is a share
of the presses shown inside or outside only.

- **Ordinary:** every team in both tournaments pressed outside far more than inside. The lowest share is 73% for
  the men and 72% for the women. Canada's 81% and 78% are close to the medians of 79% and 79%.
- **Stands out:** the men's pressures were the shortest of all 48 teams, 1.42 seconds on average.

**What the numbers can't show:**

- That Canada's width was right, or that being narrow caused a recovery or a goal. FIFA gives an average per
  phase, not the width when the ball was lost.
- A style: four matches per team are too few to prove one.
- Casey Stoney's team. The women's numbers are from Paris 2024, before she started.
- Where the men's width ranks among 48 teams. Only Canada's reports were read.
- Whether Canada cut passing lanes, forced play to one side of the pitch, or used set triggers.

The new values stay out of the facts table, because a new metric there would change the saved answers of Ask the Match.

## Key moments

The rule, the off-ball measures and their limits are in [`moments/README.md`](moments/README.md). The
goals come from tournaments in 2022 to 2024, never 2026. Their matches are not in `dim_match`.

## Things to know about the data

- Phase shares do not add up to 100, and are not rescaled.
- `CONTEST` in `team_key_stats` is possession nobody controlled. It goes to `rejected_rows`.
- Attempts, total passes and defensive pressures hold two numbers in one cell in `team_key_stats`,
  such as `13 (4)`. They go to `rejected_rows`. Total and direct pressures are still loaded, from
  `team_defensive_pressure`.
- `source_page` is null for the `key` and `phase` families, because those CSVs have no page number.
- `matches.csv` has no shoot-out result for `2026-M088-AUS-EGY`, a knockout match that ended 1-1.
- Forced turnovers appear twice for the men, under `key` and `pressure`. The women have only `key`.
- Every definition in `dim_metric` is `pending`: FIFA's wording has not been checked. `higher_means`
  is read from the label alone, and `principle` is this project's own grouping.

## Credits

Match data: [Alamyy/Worldcup26](https://github.com/Alamyy/Worldcup26), CC BY 4.0, taken from
post-match summary reports by the [FIFA Training Centre](https://www.fifatrainingcentre.com/).
FIFA's PDFs are only read locally. They are never committed or republished.

Goals and player positions: [StatsBomb open data](https://github.com/statsbomb/open-data), used under
its user agreement. The xT grid is Karun Singh's, from `libs/statsbomb`.
