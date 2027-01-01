---
title: Canada stage 1b, the women's Paris 2024 data
status: done
started: 2026-12-31
completed: 2026-12-31
repo: football-analytics
area: ai/canada_style
related_prs: []
related_docs: [docs/specs/canada-01b-paris-2024.md, docs/canada/handoff-1b.md, ai/canada_style/README.md]
tags: [canada, dbt, duckdb, paris-2024, fifa-pdf]
---

# Canada stage 1b, the women's Paris 2024 data

## Summary

The facts table now also holds the women's Paris 2024 Olympic tournament: 1,664 values from 26 matches and 12 teams, read by code from FIFA's match report PDFs. Canada ranked 2nd of 12 for time in a high press and 9th for goals. No number was unreadable.

## Context

It is Canada's most recent senior women's tournament with public pressing, phase and shape data. The numbers predate head coach Casey Stoney, and are ranked only against the other 11 teams at Paris 2024.

## What was done

- `make canada-paris` downloads the reports once, reads them, writes three committed CSVs and rebuilds the table.
- The PDF reader gained match details, key stats, pressures and team shape.
- Three staging models feed the existing marts. Women's team IDs end in `-W`.
- New dbt tests check goals against scores, falling line height, men and women kept apart, and Canada's control values.
- The stage 1 `full_data` tests now read their numbers from `control_values.json`.

## Key decisions

- Shape is read from where each number sits on the page, because the page text does not say which number is which.
- A missing or repeated number is left empty and rejected as `unreadable_in_pdf`. The completeness test accepts that for Paris only.
- The parsed CSVs are committed, so `make canada` needs no PDFs.
- `match_id` is FIFA's report number, as in `control_values.json`.
- One stadium name has an unreadable character, so that venue is blank rather than corrected by hand.

## Outcome

Built on `claude/canada-01b-paris-2024`. Still open: all 64 metric definitions are `pending`.

## Where to look for more

- Spec: `docs/specs/canada-01b-paris-2024.md`
- Code and data notes: `ai/canada_style/README.md`
- Notes for the next stage: `docs/canada/handoff-1b.md`
