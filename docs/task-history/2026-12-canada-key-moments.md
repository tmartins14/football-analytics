---
title: Canada stage 2, the key moment before each goal
status: done
started: 2026-12-31
completed: 2026-12-31
repo: football-analytics
area: ai/canada_style
related_prs: []
related_docs: [docs/specs/canada-02-key-moments.md, docs/canada/handoff-2.md, ai/canada_style/moments/README.md]
tags: [canada, statsbomb, xt, 360, dbt]
---

# Canada stage 2, the key moment before each goal

## Summary

A rule now names the key moment before eight Canada goals from 2022 to 2024: the action that raised Canada's chance of scoring the most in the last 20 seconds. All eight answers match the trial's control values. Two are close calls.

## Context

The 2026 tournaments have no public action-by-action data, so the goals come from earlier ones. Nothing is tagged by hand and no model writes the reasons.

## What was done

- `make canada-moments` downloads the six matches, scores each action, reads the player positions and writes `output/moments.json`.
- Three dbt marts hold the goals, the actions and the key moments. dbt recomputes the pick and compares it with the control values.
- Tests run on saved events. One live test is marked `integration`.

## Key decisions

- The computed CSVs are committed, so `make canada` needs no StatsBomb download.
- Space around the receiver is left empty when the pass ended outside the camera view. The nearest visible opponent was 27 yards away in one case, which says nothing about the real gap.
- The 2024 goals have positions only at the shot, so they get no count of opponents taken out.
- "Ismael Koné" in StatsBomb is written "Ismaël Koné", as in the contracts.

## Outcome

Built on `claude/canada-02-key-moments`. Five of the eight goals began from a throw-in, corner or free kick, which is too small a sample to conclude anything.

## Where to look for more

- Spec: `docs/specs/canada-02-key-moments.md`
- The rule and its limits: `ai/canada_style/moments/README.md`
- Notes for the next stage: `docs/canada/handoff-2.md`
