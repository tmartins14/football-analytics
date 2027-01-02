# Handoff: stage 4, Ask the Match
Gate A is approved. All 25 questions have run, and the prompts are frozen at v3. Tyler's number marks and answer approvals are still to come.
## The runs (UTC day 2027-01-02, except the rejected key on 2027-01-01)
| Run | Prompts | Calls | Logged cost | Result |
| --- | --- | --- | --- | --- |
| Rejected key | v1 | 20 | US$1.17, counted at the maximum | every call failed with 401 |
| First | v1 | 78 | US$0.80 | 14 of 20 answered |
| Second | v2 | 80 | US$0.86 | 12 of 20 answered |
| Third | v3 | 76 | US$0.81 | 15 of 20 answered |
| Holdouts, once | v3, frozen | 23 | US$0.25 | 4 of 5 answered, r5 refused |
- **Scores over all 25** (`ask/EVAL.md`): passage in the top five 83.3%, target 90%, **missed** (b1 and b6); numbers matched 100%;
  correct refusals 5 of 5; claims supported not scored yet. `ask/cache/holdout_run.json` blocks any other prompts from now on.
- **Weak answers, accepted by Tyler:** b1 uses counter-attacks, not attacking transition. b5 gives shares without ranks. i4 is refused.
- **Weak holdout, not tuned:** b4 opens with what the coaches want, and leaves out that the women's high block was wider than their opponents'.
## After the second run: the Qatar note and prompts v3
- **Note:** every men's sentence with an average, a rank, or a highest or lowest match says "without the Qatar match". `_without` in `tools.py`
  builds it from `EXCLUDED_LABEL`. The receipt labels and the highest and lowest text the judge reads say it too. The women's do not.
- `plan.v3` and `draft.v3` replace v2 in `config.yaml`. v1, v2, `judge.v1`, and the earlier saved answers are unchanged.
- **Plan v3:** how both teams play needs a search for what they share, without a team filter, then the same metrics for each team.
- **Draft v3:** such an answer opens with what the teams share, never with one team's number. Only the prompt asks for this. Code does not check it.
- **Menu** (`Tools.menu`): marks the match that averages leave out and the metrics only the men have, and lists the metrics of each principle.
## Files added
- `ai/canada_style/ask/`: `index.py`, `tools.py`, `answer.py`, `check.py`, `evaluate.py`, `model_calls.py` (not in the
  spec's list: gate, prices, cap and log), `config.yaml`, `prompts/`, `library/`, `cache/README.md`, `README.md`
- `tests/canada_style/`: `conftest.py`, `test_ask_{library,check,answer}.py`, `fixtures/ask/` (`adversarial.yaml` is new)
## Commands that work (exit 0, no API key)
`make canada`, `make canada-test`, `make canada-answers DRY_RUN=1`, `bash scripts/check_docs.sh`, `bash scripts/check_tests.sh`
## Outputs
- `ask/library/sources.yaml`: 49 (38 outside documents, 11 notes). `ask/library/passages.jsonl`: 229 (47 outside, 182 from notes)
- `ask/EVAL.md`: 25 questions, v3 prompts. `ask/claim_marks.yaml`: 49 entries, 24 marked. `output/answers.json`: nine answers, none approved
## How claims are checked (fourth build, with fixes)
- **The model never writes a claim.** It gives an evidence ID and a sentence name, and code copies the sentence. `tools.py`
  writes the ones about facts and goals (1,412). `library/sentences.yaml` (new, like `voices.yaml` not in the spec's list) holds the 134 about
  passages. Any other text is blocked. What is `missing` comes from a fixed list too, `REASONS` in `tools.py`.
- **Main claim:** it has its own field. If it fails, the retry must fix it or give a new one that passes. Leaving it out, or
  moving up a claim the first draft offered beside it, gives `not_measured`, except in the swap below.
- **Tests, with a judge that approves everything:** 273 false claims and 32 true ones in a model's words are blocked, and all
  134 library sentences are saved.
- **Limits of the judge:** the spec shows it only the claim and its evidence. So it can't say whether a claim answers the question,
  and it can't compare a sentence with the web page. The first rests on the draft prompt and the claim marks, the second on gate A.
- **Known gaps refuse in code, whatever is picked.** Of the 20 open questions only r1 to r4 match. r5, a holdout, was refused too.
## Whose voice counts (Tyler's request with gate A)
- `library/voices.yaml` gives all 134 sentences a voice: 57 canada, 39 writer, 31 definition, 3 report, 3 notes, 1 opponent.
- **Search:** `WRITER_WEIGHT` in `index.py` (0.95) holds back the 11 passages that only offer writers' or opponents' views.
- **Code:** a writer's or opponent's view can't lead an answer if the evidence has a fact, a goal or a Canada sentence about the
  same team. If that is the main claim's only problem, the retry may swap it with a claim offered beside it. Left to the
  prompt: articles on the women's 2026 team, and a Canada sentence in the writer's own passage.
## Pending for Tyler
- After stage 4c, with the proofs open: mark the 25 number entries in `ask/claim_marks.yaml`. The 24 from articles and FIFA pages are marked.
- Then run `make canada-answers` again with the key. It scores the marks, and should make zero new calls. That has not been shown on this state.
- Then read the nine answers in `output/answers.json`. Each `approved_by` is null until Tyler has read it, and the release check fails on any null.
- Read `METRIC_WORDS` in `tools.py` (how FIFA's metrics are worded). Their 64 definitions are still pending.
- `expected_passages`, approved at gate A after seeing the search results for the open questions. The holdouts were first searched in their one run:
  i1 `tsn-style-02`; i2 `tsn-style-01`; i3 `tsn-style-03`; i4 `tsn-style-04`; i5 `fifa-efi-explained-01`; i6 `tsn-style-05`;
  b1 `tsn-style-01`; b2 `tsn-marsch-vision-01`; b4 `tsn-style-02`; b5 `tsn-style-01`; b6 `tsn-world-cup-lessons-01`;
  b7 `tsn-style-01`. b3 and the e and r questions need none.
- **b1 and b6 miss the top five**: 10 of the 12 are found. The summaries were not tuned to win them.
- **Thin evidence:** i4 (no page defines dynamic possession) and b6 (the men's weaknesses need another search by the plan).
## Library: left out
- Could not be opened: two Canada Soccer pages on Heiner-Møller's appointment (403), MLSsoccer on the September 2024
  win over the USA (504), The Analyst on the Copa América 2024 semi-finals (403). Elite Soccer: only the free part was read.
- Not indexed, because they are copies: `epv.md`, `obso.md`, `skillcorner_progressive_passing.md`.
## What the next stage would trip over
- **The saved answers depend on the metrics menu.** A new metric in the facts table changes every cache key, and the holdouts can't run again.
  So stage 4b keeps its new readings out of that table.
- **fastembed is 0.10.1, not 0.4.2.** 0.4.2 conflicts with `pdfplumber` over Pillow. `requires-python` is now `>=3.12,<3.13`,
  because no version resolves for 3.13 beside `socceraction`.
- **The call log is `ask/cache/ops_model_call.jsonl`**, not a table. The cap is counted from it, by UTC day. Commit it after a run.
- **Known gaps are matched by words in the question** (`GAPS`), written with the questions in view. The refusal score partly measures them.
  "How does Canada play under Stoney?" is refused too, although articles describe it.
- **Editing a summary means editing `sentences.yaml` and `voices.yaml` too** (voices go by order), then `uv run python -m ai.canada_style.ask.index`. It stops if they differ.
- **"Reported" follows the passage text.** Any 2026 article that mentions the women needs it, also in a claim about both teams.
