# Canada run state

Contract version: 1.0.0

| Stage | Branch | Commit | Builder | Checker | PR | Open gates |
| --- | --- | --- | --- | --- | --- | --- |
| setup | `claude/canada-00-setup` | c1b9534 | n/a | n/a | https://github.com/tmartins14/football-analytics/pull/41 | none |
| 1 | `claude/canada-01-facts-table` | b8c62fc | done | PASS | https://github.com/tmartins14/football-analytics/pull/42 | none |
| 1b | `claude/canada-01b-paris-2024` | c6b5c37 | done | PASS | https://github.com/tmartins14/football-analytics/pull/43 | none |
| 2 | `claude/canada-02-key-moments` | 2936c29 | done | PASS | https://github.com/tmartins14/football-analytics/pull/44 | none |
| 3 | `claude/canada-03-visuals` | 2151c2b | done | PASS | https://github.com/tmartins14/football-analytics/pull/45 | none; B approved and C cleared 2027-01-01 |
| 4 | `claude/canada-04-ask-the-match` | 4d713e8 | stopped after the fourth build | FAIL (fourth), two sentences | | A |

Left out for lack of data: none

Next action: stopped, Tyler decides. The code passes. Two of the 134 library sentences say more than their page: `si-what-if-01` (Ouahbi spoke about the Morocco match, not the whole World Cup) and `tsn-style-03` (Stoney spoke about how young players train). The checker also noted, without failing it: a judge that approves everything lets an article sentence answer r1, r2 or r3; goal minutes count from 0, so Shaffelburg's goal reads 12 and not 13th; the README is wrong about a main claim that passed when the retry returns `not_measured`. No API call was made.

Gate C cleared on 2027-01-01: Tyler published `footballd3` 0.1.5 to npm. The published files match `main` at 8fc9704.

Merge state on 2027-01-01: stages 1, 1b and 2 (pull request 46), the dark-mode fixes (47) and stage 3 (45) are all in `main`. Stage 4 has `main` merged in, and its pull request goes to `main`.

Decisions by Tyler:

- 2027-01-01, stage 4, fourth try: claims from articles and notes use library sentences. The model picks sentences already written in the library and never writes its own. Every sentence that can be picked must be accurate to its source page and is checked before gate A. A failed main claim makes the answer `not_measured`, also when the retry leaves it out.
- 2027-01-01, stage 4: a third try is allowed after two failures, with a stricter claim check. The model points to a fact, and code writes in the number, team, metric and rank. Comparisons use a fixed set of phrasings that code can verify, and anything else is blocked. The judge is told to check the numbers too.
- 2027-01-01, gate B: Tyler approved the chart screenshots at 59b6a41.
- 2027-01-01, gate B, second look: fix the "Key moment" label in `momentMap` so it never touches or crosses the pitch edge. Nothing else changes.
- 2027-01-01, gate B, first look: changes needed. Wide screens must not leave large empty areas beside the pitch charts. Where there is room, the text may sit beside the pitch, as in the mockup, instead of under it as the stage 3 spec says. Screenshots must show the padding the page will give. The components add no outer padding of their own, because the page supplies it.
- 2026-12-31: Python functions in the Canada project use snake_case, as the stage 1 spec says. Tyler's camelCase rule applies to JavaScript only.

Spec questions waiting for Tyler:

- Gate A falls mid-stage. Plan: one builder works up to the gate with fake responses, and after Tyler approves, a new builder gets the approval in its message and makes the real calls.
- Before 5: some mockup copy holds numbers that no output file carries.
- Stage 4 (suggestion): no stage fills in the 64 pending metric definitions. Stage 4 reads the FIFA pages, so it could.
