---
title: Canada stage 4, Ask the Match
status: in-progress
started: 2027-01-01
completed: ongoing
repo: football-analytics
area: ai/canada_style/ask
related_prs: [48]
related_docs: [docs/specs/canada-04-ask-the-match.md, docs/canada/handoff-4.md]
tags: [canada, rag, claude, evaluation, duckdb]
---

# Canada stage 4, Ask the Match

## Summary

A question answerer now finds text in a library and numbers in the facts table, picks finished sentences as cited claims and checks each one. No model writes a claim. All 25 questions have run, the five holdouts once with frozen prompts. Three of the four scores are in, and the search target was missed.

## Context

Stages 1 to 3 produced the numbers and the charts. The page also needs short answers that set what the coaches say against what was measured, with a source for every claim.

## What was done

- `library/`: 38 outside documents, opened and summarised, plus 11 of Tyler's notes, as 229 passages.
- `library/sentences.yaml`: the 134 sentences about passages that an answer may show, each compared with its page.
- `library/voices.yaml`: whose voice each of those sentences carries.
- `index.py`: local embeddings and DuckDB keyword search, joined by reciprocal rank fusion.
- `tools.py`: the five lookups, and a list of known gaps.
- `answer.py`, `check.py`, `model_calls.py`: plan, gather, pick sentences, check, judge, one retry, saved answers, daily cap and call log.
- `prompts/plan.v2.md`, `prompts/draft.v2.md`: general rules added after the first real run, which used v1.
- `prompts/plan.v3.md`, `prompts/draft.v3.md`: after the second run, a clearer rule for questions about both teams.
- `evaluate.py`: the four scores, `EVAL.md`, Tyler's claim marks, `answers.json` and the release check.

## Key decisions

- `model_calls.py` is not in the spec's file list. The gate, the prices, the cap and the log sit in one file, so no other code can reach a model.
- Passages carry no readings. A number that only an article states fails the check.
- Two versions of the check looked for wrong numbers and comparison words in the model's sentences. Both let false claims through, because a list of bad words is never complete. Tyler approved a stricter design on 2027-01-01.
- The model now points to a fact and names a phrasing. `tools.py` writes the whole sentence, with the number, team, metric, rank and opponent. The model's own words about a fact are blocked, even if they are true.
- The third version let a model write claims about passages from a list of reviewed words. "Canada is fast, opponents calm." still passed. Tyler decided that claims about passages must be library sentences too, picked by ID. The word list and the patterns are gone.
- A sentence with a statistic, a rank or a cause can't be picked. It stays in the passage, so a search can find it.
- The main claim has its own field in the draft. Before, a retry that left out a failed main claim was still saved as an answer.
- A question that matches a known gap is refused in code, whatever is picked. Before, an article sentence could still answer it. Tyler approved this on 2027-01-01.
- Six library sentences told one match or one group as something wider. They now name the match or the group, or say less.
- Five more library sentences gave the wrong time, left the match unclear or said "the" where the page says "a". All 131 outside sentences were checked against their pages for this, and only wording changed.
- With gate A, Tyler asked for more weight on Canada's coaches and Canada Soccer. Each sentence has a voice, set from what it says, because match reports also quote coaches.
- The search holds back writers' passages instead of lifting Canada's, so definitions and notes do not lose to Canada's voices. The weight was chosen from the fusion formula, before its results were seen.
- Code stops a writer's view from leading when a fact or a Canada sentence about the same team is in the evidence. Articles on the women's 2026 team are exempt, because nothing about that team was measured.
- When that is a main claim's only problem, the retry may move up a claim offered beside it. Otherwise a draft with the right claims in the wrong order would be refused.
- The judge can't say whether a claim answers the question, because the spec shows it only the claim and its evidence.
- The first claims in `tests/canada_style/fixtures/ask/adversarial.yaml` were written before the code, and more were added to attack it. Each false one runs through the whole path with a judge that approves everything.
- The judge checks numbers, teams, metrics and ranks too, and is no longer told that they have been checked.
- "Reported" and "Paris 2024, before Casey Stoney" depend on what a passage says, not on how it is filed.
- All 38 outside summaries were rewritten so that each sentence stands alone, and compared with their pages again.
- The cap adds the most the next call could cost, not a guess. The SDK's own retries are off, so every attempt is counted.
- The call log is a JSON Lines file in git, not a table in `canada.duckdb`. That database is ignored by git and can be deleted, which would reset the cap.
- The spec's fastembed 0.4.2 needs Pillow below 11, and `pdfplumber` needs 13. The project uses a newer fastembed. uv could only resolve it with Python limited to 3.12, which `.python-version` already sets.

- After the first run, Tyler asked for better prompts for four weak answers. The new rules cover kinds of question, such as how two things relate or how both teams play. None names a test question, and a test checks that no prompt repeats five words in a row from an open one.
- The plan was never told that the averages leave a match out, so it fetched single matches instead. The menu now says it, because it is a fact about the data and not a rule.
- The menu lists the metrics of each principle from stage 3's own list. A plan had to guess them from names, and the saved ones missed the metric that fits best.
- The draft may no longer refuse because no sentence links two facts. No sentence ever will, since the data never shows a cause. Refusals for predictions, what-ifs, unfair questions and undefined terms stay.
- v1 and v2 files are kept, because the saved answers and the log name them.
- After the second run, Tyler asked that every men's average or rank says that the Qatar match is left out. The judge had rejected one average for this and let others pass. Code writes the note, so it can't be forgotten. It says "without the Qatar match" and not that only Canada leaves it out, because the match is dropped for Qatar too.
- Answers about how both teams play now need what the teams are meant to do as well as numbers, and open with what they share. In the second run one listed numbers only, which reads as a comparison across two tournaments. This stands in the prompts, not in a code check.
- After the third run, Tyler froze the v3 prompts and accepted the known weak points, so that the five holdouts could run once.
- Tyler marked the claims from articles and FIFA pages. The number claims wait for stage 4c, which shows the data behind each one.

## Outcome

Of the 20 open questions, 14 got an answer in the first run, 12 in the second and 15 in the third. Four of the refusals are right in every run. Of the five holdouts, four were answered and the prediction was refused.

Over all 25, every number matched and all five refusals are right. The search found the expected passage for 10 of 12 questions (83.3%), so the 90% target was missed. The holdout on how compact Canada is when pressing high got a weak answer, and it was left as it is.

Next: after stage 4c, Tyler marks the number claims, a last run scores them, and Tyler reads the nine answers in `answers.json`.

## Where to look for more

- `ai/canada_style/ask/README.md`
- What is pending, and what to approve: `docs/canada/handoff-4.md`
