---
title: Canada stage 3, the scorecard and three visuals
status: done
started: 2027-01-01
completed: 2027-01-01
repo: football-analytics
area: ai/canada_style, libs/footballd3
related_prs: []
related_docs: [docs/specs/canada-03-visuals.md, docs/canada/handoff-3.md]
tags: [canada, footballd3, d3, charts, fifa]
---

# Canada stage 3, the scorecard and three visuals

## Summary

Python now writes the scorecard and the chart data, and footballd3 has three new components: `rankStrip`, `blockShape` and `momentMap`. Every control value matches. The screenshots wait for Tyler's approval.

## Context

Stages 1 to 2 built the facts table and the key moments. The page needs them as flat files, and as charts that show each verdict before it is read.

## What was done

- `extract_shapes.py` reads the shape page in FIFA's reports for the five men's matches and keeps the page numbers.
- `export_visuals.py` computes every rank, median and label, and stops if one differs from the control values.
- The three components draw those files at 340 px and wider, in light and dark.
- `footballd3` is set to 0.1.5. It is not published.

## Key decisions

- FIFA's three shape numbers are width, length and line height. The line height falls from high to low block in every match, and the arrows on `2026-M051-SUI-CAN`, page 28, agree.
- The result of the check by eye is a constant in `extract_shapes.py`. Turning it off removes `block_shapes.json` at the next export.
- `momentMap` crops a full pitch to get its half pitch, because the half mode in `pitch.js` shows the other end.
- Positions taken at the shot are shown as "Players at the shot", never as the key moment.
- `playAnimation` draws passes in the brand rose. `momentMap` overrides that with a style rule, because existing components were out of scope.

- After Tyler's first look at gate B, `blockShape` and `momentMap` put the text beside the pitch on wide charts. The switch depends on the chart's width, not the window's. `momentMap` lists the steps beside the key moment too, as the mockup does, so the space is not empty.
- The components add no outer padding, because the page supplies it. The screenshots now show each chart in a padded card on the page background.
- After his second look, the "Key moment" and "Close second" labels in `momentMap` stay inside the pitch's lines. The label's width was a guess of 7.6 px per character, so it could run past the edge. It is now measured in the browser. The labels also keep clear of the key arrow and the badges, which moved the label in the four `moment-map-move` screenshots.
- The tests for those label positions are now 30 small cases instead of 3. One of them passed the default 5-second limit on GitHub's runner. They check the same goals, widths and labels as before.

## Outcome

Built on `claude/canada-03-visuals`. One problem is open: npm's 0.1.4 has dark-mode fixes that are only on the unmerged branch `player-match-analysis`. Publishing 0.1.5 without them would undo them on the site.

## Where to look for more

- Spec: `docs/specs/canada-03-visuals.md`
- Screenshots: `docs/canada/screenshots/`
- Each component's `README.md`
- Notes for the next stage: `docs/canada/handoff-3.md`
