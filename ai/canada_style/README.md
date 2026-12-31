# canada_style

Does Canada play the way it says it wants to? This project loads match data into
one tested facts table. Anything built on top reads its numbers from there.

The specs are `docs/specs/canada-*.md`. The data contracts are in `contracts/`.

## Commands

Run these from the repo root.

| Command | What it does |
|---|---|
| `make canada` | Downloads the CSVs, builds and tests the facts table, writes `output/run_manifest.json` |
| `make canada-test` | Runs the unit tests on Canada's five matches, with no network |
| `make canada-verify` | Compares four metrics with FIFA's PDFs, writes `output/fifa_check.json` and updates the manifest. Run `make canada` first |
| `make canada-docs` | Builds the dbt docs site from the last run, including the lineage graph |

To query the table:

```bash
uv run python -c "import duckdb; print(duckdb.connect('ai/canada_style/transform/canada.duckdb', read_only=True).sql('from fct_team_match_metric limit 5'))"
```

## How it fits together

```
fetch.py            7 CSVs at a pinned commit      -> data/raw/ (not in git)
transform/staging   read as text, cast, long shape -> stg_team_metrics, with a reject_reason
transform/marts     dim_match, dim_team, dim_metric, fct_team_match_metric, rejected_rows
build.py            runs the steps above           -> logs/<run_id>.jsonl, output/run_manifest.json
verify_fifa.py      reads FIFA's PDFs (fifa_pdf.py) -> output/fifa_check.json
```

- **The grain** of `fct_team_match_metric` is one row per `match_id, team_id, metric_id, source_id`.
  A new source adds a staging model and an entry in `stg_team_metrics.sql`. It never changes the grain.
- **Metric IDs** are made from the source's own labels, such as `phase.out_of_possession.counter_press`.
  `transform/seeds/metric_definitions.csv` needs a row for each one.
- **If a build fails**, the last good manifest stays in place. `canada.duckdb` does not: it holds the
  failed build until `make canada` passes again.
- **If a download's hash changes**, the run stops. Delete `data/raw/` to accept the new file.

## Test tags

| Tag | Run by | Checks |
|---|---|---|
| none | every build, including the fixtures | Grain, nulls, keys, both teams present, percentages, no `CONTEST` |
| `full_data` | `make canada` | Row counts, 104 matches, 48 teams, Canada's control values |
| `release` | `make canada-verify` | Values read from FIFA's PDFs equal the facts table |

## Things to know about the data

- Phase shares do not add up to 100, and are not rescaled.
- `CONTEST` in `team_key_stats` is possession nobody controlled. It goes to `rejected_rows`.
- Attempts, total passes and defensive pressures hold two numbers in one cell in `team_key_stats`,
  such as `13 (4)`. They go to `rejected_rows`. Total and direct pressures are still loaded, from
  `team_defensive_pressure`.
- `source_page` is null for the `key` and `phase` families, because those CSVs have no page number.
- `matches.csv` has no shoot-out result for `2026-M088-AUS-EGY`, a knockout match that ended 1-1.
- Every definition in `dim_metric` is `pending`: FIFA's wording has not been checked. `higher_means`
  is read from the label alone, and `principle` is this project's own grouping.

## Credits

Match data: [Alamyy/Worldcup26](https://github.com/Alamyy/Worldcup26), CC BY 4.0, taken from
post-match summary reports by the [FIFA Training Centre](https://www.fifatrainingcentre.com/).
FIFA's PDFs are only read locally. They are never committed or republished.
