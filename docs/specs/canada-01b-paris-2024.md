# SPEC: canada-01b-paris-2024

Stage 1b of `canada-00-run`.

## Goal

Load the women's Paris 2024 Olympic tournament into the same facts table, read by code from FIFA's match reports.

## Why this tournament

It is the most recent senior women's tournament for Canada with public pressing, phase and shape data. The 2026 Concacaf W Championship has only box scores. Two limits always travel with these numbers:

- They predate head coach Casey Stoney, who started in 2025.
- They are ranked only against the other 11 teams at Paris 2024, never against the men's World Cup.

## Source

The [match report hub](https://www.fifatrainingcentre.com/en/game/tournaments/olympic-football-tournament/2024/post-match-summary-reports-women.php) lists 26 matches. Reports are at:

`https://www.fifatrainingcentre.com/media/native/tournaments/olympic-football-tournament/report_<id>.pdf`

- IDs run from 134618 to 134643. The first file is named `report_134618-1.pdf`.
- Canada's matches: 134619 New Zealand (2–1), 134621 France (2–1), 134623 Colombia (1–0), 134639 Germany (0–0, lost on penalties).
- The hub also links files under `u20wc-argentina` and one named `senegal-israel.pdf`. Those are not these matches. Ignore them.
- Download once, record each sha256, keep the PDFs out of git, and never republish them.

## Files

```
ai/canada_style/fifa_pdf.py                shared PDF reader; reuse the one from stage 1
ai/canada_style/fetch_paris.py
ai/canada_style/data/paris_2024/           parsed values as CSV, committed
ai/canada_style/transform/                 staging model; rows join the existing facts table
tests/canada_style/test_paris.py           uses saved text extracts, no network
```

## What to load

For both teams in all 26 matches, with the page number:

- **Phases:** the same 17 phases as the men, using the same `metric_id` values
- **Key stats:** possession, goals, crosses and forced turnovers
- **Pressure:** total pressures and direct pressures
- **Shape:** the three team-shape numbers for high, mid and low block

Not in these reports: xG. Do not load it or fill it in. Skip corners; the reports do not label the total clearly.

## Keys

- `source_id` is `fifa_pdf_oft24`.
- Women's team IDs end in `-W`, so Canada is `CAN-W`. Men's and women's rows can never be mixed by accident.
- `dim_match` gets the tournament and year. `dim_team` gets `team_set`: `men` or `women`.
- Goals exclude penalty shoot-outs.

## Reading rules

- The possession line shows three numbers: first team, in contest, second team. The middle one belongs to neither side.
- "Defensive Pressures Applied" shows two numbers: total, then direct in brackets.
- If a value can't be read, record it as rejected with the reason. Never guess, and never fill a gap from another source.
- A metric is ranked only if it was read for all 12 teams in every match. Otherwise leave out its rank and say so in the handoff.

## Tests

- 26 matches, 12 teams and 52 team-match rows for every ranked metric.
- The stage 1 row counts for `wc26_csv` have not changed.
- For `fifa_pdf_oft24`, a missing value passes the completeness test only if `rejected_rows` holds a matching row with the reason. `wc26_csv` keeps the strict test.
- The stage 1 `full_data` tests read Canada's five-match table and the match and team counts from `control_values.json`, not from numbers typed into the SQL.
- Both teams' phases, pressures, turnovers and shapes in Canada's four matches match `paris_2024` in `control_values.json`.
- The third shape number falls from high to mid to low block for every team in every match. If it doesn't, stop.
- Canada's four-match averages: high press 5.0%, counter-press 13.75%, attacking transition 20.75%, counter-attack 1.0%, low block 10.5%, goals 1.25.
- Each match's goals agree with its published score.

## If it can't be done

Code must do the reading. If the reports can't be parsed reliably, return BLOCKED with the failing pages. The coordinator then skips this stage: later stages use `null` for the women, and the page says no public data could be read. Do not type numbers in by hand.

## Out of scope

The 2023 World Cup, the 2026 W Championship, comparisons between men and women, player numbers, and charts.

## Verification

```bash
make canada
make canada-paris
make canada-test
make canada-verify
bash scripts/check_docs.sh
bash scripts/check_tests.sh
```

All exit 0, and a second `make canada-paris` downloads nothing. Show Canada's rank out of 12 for high press, counter-press, attacking transition, counter-attack and goals.
