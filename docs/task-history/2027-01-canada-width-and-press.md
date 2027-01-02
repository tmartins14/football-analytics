---
title: Canada stage 4b, optimal width and how Canada presses
status: done
started: 2027-01-02
completed: 2027-01-02
repo: football-analytics
area: ai/canada_style
related_prs: []
related_docs: [docs/specs/canada-04b-width-and-press.md, docs/canada/handoff-4b.md]
tags: [canada, fifa, pdf, width, pressing]
---

# Canada stage 4b, optimal width and how Canada presses

## Summary

Code now reads Canada's width with the ball from FIFA's reports, and how the women's teams pressed at Paris 2024. It writes `style_detail.json`, which holds the width averages, three fixed sentences per team and three rank strips per team. Every control value matches.

## Context

Optimal width is one of Canada Soccer's principles, and the page only said how much Canada presses, not how. Tyler asked for both after the holdout run.

## What was done

- `fifa_pdf.py` gained readers for the in-possession shape page and for more lines of the Defensive Pressure page. The code that reads positions on a shape page is now shared by both shape readers.
- `extract_style.py` reads 31 reports into `data/style_detail/width.csv` and `pressing_paris.csv`, with page numbers. No value was rejected.
- `export_style.py` computes the measures, ranks and sentences, and stops if one differs from the control values.
- After the check, a test was added that compares every number in the committed sentences with the control values. Before it, a stale or hand-edited sentence could pass.
- After the second check, a test was added that exports the whole file again and compares it with the committed one. The men's facts it needs are saved in `fixtures/style_detail/facts.csv`, because the facts table is not in git. The wording is also stated in full in the tests.
- `_metadata` in `export_visuals.py` is now `build_metadata`, and `extract_shapes.py` has `canada_matches`, so that both are used instead of copied.

## Key decisions

- FIFA's three numbers per phase are length, width and line height, from left to right. The line height rises from phase to phase for both teams in all 31 reports, and the arrows on `2026-M073-RSA-CAN`, pages 6 and 7, agree.
- "Pressed outside" follows FIFA's Football Language page on pressing direction: forcing the player with the ball away from the centre. The share leaves out FIFA's "neutral" and "from behind", because the reports give no totals for them.
- The new values stay out of the facts table, so the saved answers of Ask the Match still match.
- If a width check fails, the whole file is removed, not only the width section. The contract needs at least one width set.

## Outcome

Built on `claude/canada-04b-width-and-press`. The checker's reading of two other reports agrees with `width.csv`.

## Where to look for more

- Spec: `docs/specs/canada-04b-width-and-press.md`
- Rules, limits and FIFA's definition: `ai/canada_style/README.md`
- Notes for the next stage: `docs/canada/handoff-4b.md`
