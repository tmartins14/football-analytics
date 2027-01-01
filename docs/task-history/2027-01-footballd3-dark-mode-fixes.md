---
title: Bring the published footballd3 0.1.4 dark-mode fixes into main
status: done
started: 2026-08-15
completed: 2027-01-01
repo: football-analytics
area: libs/footballd3
related_prs: [45, 46]
related_docs: [docs/task-history/2026-08-player-match-analysis.md]
tags: [footballd3, dark-mode, npm]
---

# Bring the published footballd3 0.1.4 dark-mode fixes into main

## Summary

`footballd3` 0.1.4 was published to npm in August 2026 from the
`player-match-analysis` branch, but two of its commits never reached `main`.
This task copied them to `main`, so the next version does not undo fixes that
are already live.

## Context

Canada stage 3 sets the version to 0.1.5 on top of `main`, which still said
0.1.3. Publishing that would have put fixed light-theme colors back into three
components.

## What was done

Cherry-picked two commits, with no change to their content:

- `aebc8f7`: `cumulativeXtChart` and `goalMouthShotPanel` use the page's theme
  colors. Sets the version to 0.1.4.
- `8696243`: `playerStatCards` does the same, and centers its text.

The originals edit `src/footballd3/`. The folder is now `libs/footballd3/`, so
git applied them there.

## Outcome

The packaged code in `libs/footballd3/` matches the published 0.1.4. Apart from
the READMEs, the only difference is the folder name in `package.json`.
Publishing 0.1.5 is still to do, after stage 3 is merged.

## Where to look for more

- The commits: `aebc8f7` and `8696243` on `player-match-analysis`.
- The components: `libs/footballd3/components/`.
