# Canada run state

Contract version: 1.0.0

| Stage | Branch | Commit | Builder | Checker | PR | Open gates |
| --- | --- | --- | --- | --- | --- | --- |
| setup | `claude/canada-00-setup` | c1b9534 | n/a | n/a | https://github.com/tmartins14/football-analytics/pull/41 | none |
| 1 | `claude/canada-01-facts-table` | b8c62fc | done | PASS | https://github.com/tmartins14/football-analytics/pull/42 | none |
| 1b | `claude/canada-01b-paris-2024` | c6b5c37 | done | PASS | https://github.com/tmartins14/football-analytics/pull/43 | none |
| 2 | `claude/canada-02-key-moments` | 2936c29 | done | PASS | https://github.com/tmartins14/football-analytics/pull/44 | none |
| 3 | `claude/canada-03-visuals` | 2151c2b | done | PASS | https://github.com/tmartins14/football-analytics/pull/45 | B approved 2027-01-01; C waits for the merge |
| 4 | `claude/canada-04-ask-the-match` | c240062 | stopped after the retry | FAIL (second) | | A |

Left out for lack of data: none

Next action: stopped. Stage 4 failed twice, so Tyler decides how to go on. The second check found that `ask/check.py` lets wrong ranks ("ranked first"), comparisons ("led all teams", "outscored") and numbers (swapped teams, wrong metric, "scored one") through, because it looks for listed words. Everything else passed or waits for gate A. No API call was made.

Before gate C: commits aebc8f7 and 8696243 from `player-match-analysis` must reach `main`, or publishing 0.1.5 undoes live dark-mode fixes.

Merge state on 2027-01-01: pull requests 42, 43 and 44 are merged, but into the branches below them. `main` holds only the setup (41). `claude/canada-01b-paris-2024` on GitHub holds stages 1, 1b and 2, and stage 3 starts from it.

Decisions by Tyler:

- 2027-01-01, gate B: Tyler approved the chart screenshots at 59b6a41.
- 2027-01-01, gate B, second look: fix the "Key moment" label in `momentMap` so it never touches or crosses the pitch edge. Nothing else changes.
- 2027-01-01, gate B, first look: changes needed. Wide screens must not leave large empty areas beside the pitch charts. Where there is room, the text may sit beside the pitch, as in the mockup, instead of under it as the stage 3 spec says. Screenshots must show the padding the page will give. The components add no outer padding of their own, because the page supplies it.
- 2026-12-31: Python functions in the Canada project use snake_case, as the stage 1 spec says. Tyler's camelCase rule applies to JavaScript only.

Spec questions waiting for Tyler:

- Gate A falls mid-stage. Plan: one builder works up to the gate with fake responses, and after Tyler approves, a new builder gets the approval in its message and makes the real calls.
- Before 5: some mockup copy holds numbers that no output file carries.
- Stage 4 (suggestion): no stage fills in the 64 pending metric definitions. Stage 4 reads the FIFA pages, so it could.
