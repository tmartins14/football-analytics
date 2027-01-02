# Canada run state

Contract version: 1.0.0

| Stage | Branch | Commit | Builder | Checker | PR | Open gates |
| --- | --- | --- | --- | --- | --- | --- |
| setup | `claude/canada-00-setup` | c1b9534 | n/a | n/a | https://github.com/tmartins14/football-analytics/pull/41 | none |
| 1 | `claude/canada-01-facts-table` | b8c62fc | done | PASS | https://github.com/tmartins14/football-analytics/pull/42 | none |
| 1b | `claude/canada-01b-paris-2024` | c6b5c37 | done | PASS | https://github.com/tmartins14/football-analytics/pull/43 | none |
| 2 | `claude/canada-02-key-moments` | 2936c29 | done | PASS | https://github.com/tmartins14/football-analytics/pull/44 | none |
| 3 | `claude/canada-03-visuals` | 2151c2b | done | PASS | https://github.com/tmartins14/football-analytics/pull/45 | none; B approved and C cleared 2027-01-01 |
| 4 | `claude/canada-04-ask-the-match` | 6e623e7 | done, all 25 questions run, holdouts once | PASS | https://github.com/tmartins14/football-analytics/pull/48 | none; A approved 2027-01-01. 25 number marks and nine answer approvals wait for Tyler until after 4c |
| 4b | `claude/canada-04b-width-and-press` | 8db3f65 | done, two tries | FAIL twice, on test coverage only; the data, output and wording are right | none | Tyler decides on a third try |

Left out for lack of data: none

Next action: a third builder adds one test to stage 4b that rebuilds the content of `style_detail.json` and compares it with the committed file, and the checker checks again. Then 4c, Tyler's marks and approvals, and stage 5. Pull request 48 is not merged before the marks and approvals are in.

Stage 4b, second check at 8db3f65: every control value, committed reading, rank and sentence is right. The spec's own line, that tests compare the file with the control values, passes. It fails because changes to other content of the committed `style_detail.json` pass the tests: the words of the women's "narrow" sentence, the `comparison` field, the other teams and medians in the strips, the start of two sentences, and the definition and its note. The coordinator had asked the checker to change words as well as numbers. Proposed fix: one test that rebuilds the content and compares it with the committed file.

Stage 4 check at 6e623e7: the checker replayed the full run from the saved answers, with a sender that stops on any call, and it made zero new calls. Two gaps in the stage 4c spec need Tyler's approval before 4c starts: its file list leaves out `ask/model_calls.py`, which must log the claim's text, and it lists an "opponent" field that the schema calls `label`. A third gap is in the stage 5 spec: it says that passing lanes are not measured, but the stage 4b spec also wants the page to name play forced to one side and set triggers.

Holdout run on 2027-01-02, with the frozen v3 prompts: i6, e7, b4 and b7 were answered and r5 was refused, for US$0.25. Over all 25 questions, the search found the expected passage in 10 of 12 (83.3%, target 90%, missed), every number matched, and all five refusals are right. Known weak point: b4 opens with what the coaches want, and gives only the length of the high block. The women's high block was also wider than their opponents', 39.75 m against 35.75 m, which the answer leaves out.

Gate C cleared on 2027-01-01: Tyler published `footballd3` 0.1.5 to npm. The published files match `main` at 8fc9704.

Merge state on 2027-01-01: stages 1, 1b and 2 (pull request 46), the dark-mode fixes (47) and stage 3 (45) are all in `main`. Stage 4 has `main` merged in, and its pull request goes to `main`.

Decisions by Tyler:

- 2027-01-02, stage 4b: a third try is allowed after two failures, to add the missing test. The run then goes on, and stops before any front-end work (stage 5).
- 2027-01-02, stage 4c: Tyler approved a new stage for the proof behind every claim, with one change to the draft: the proofs are listed in the last section of the page, not under each claim. The 25 number entries are marked after this stage, with their proofs open, and the nine answers are approved then too.
- 2027-01-02, stage 4b: Tyler approved a new stage for optimal width and how Canada presses, with the changes to the locked files listed in `CHANGES.md`. It runs after stage 4 and does not touch Ask the Match.
- 2027-01-02, stage 4: Tyler read the 19 different claims that come from articles and FIFA pages, and marked them all as supported (24 entries). The other 25 entries are numbers and wait for stage 4c.
- 2027-01-01, gate A: Tyler approved the 25 questions, the proposed expected passages, the library as it is, the models, the prices and the US$5 daily cap, and that the coordinator writes this into the two files. That happens after the weighting change below is checked.
- 2027-01-01, stage 4, after the third real run: the v3 prompts are frozen and the five holdouts run once. The known weak points in b1, b5 and i4 and the missed search target are accepted and reported.
- 2027-01-01, stage 4, after the second real run: every sentence with a men's average or rank says that the Qatar match is left out, written by code. Questions about both teams cover what the coaches want as well as each team's own numbers, and open with what the teams share, never with one team's number. The open questions then run a third time.
- 2027-01-01, stage 4, after the first real run: a builder improves the prompts for the weak answers (b1, e3, b5, b6) with general rules, not rules written for single questions. i4's refusal stays, and the search is not tuned to the questions; a missed search target is reported as missed. The prompts stay unfrozen and the holdouts locked until Tyler has run the open questions again.
- 2027-01-01, stage 4, with gate A: the library stays complete, but the coaches' own words and Canada Soccer's plans get more weight than journalists' views, in the search and in which sentences are picked.
- 2027-01-01, stage 4, after the fifth check: the coordinator may have wording-only problems in library sentences fixed and rechecked without stopping, and lists every such change at gate A. It still stops for anything in the code, for anything that changes what an answer can say, or if the wording is not clean after two more rounds.
- 2027-01-01, stage 4, after the fourth check: fix the two library sentences that say more than their page, make code refuse a question that matches a known gap even when an article sentence is picked, and correct the README. Two things stay as they are: the one retry may replace a failed main claim with another that passes, and goal minutes stay StatsBomb's, as the stage 2 spec says.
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
