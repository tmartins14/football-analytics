# Handoff: stage 4, Ask the Match
Gate A is approved. The 20 open questions ran once, with `plan.v1` and `draft.v1`: see `ask/EVAL.md`.
## Prompts v2 (not run with a model, so their effect on real answers is unproven)
- `plan.v2` and `draft.v2` replace v1 in `config.yaml`. The v1 files, the saved answers, the log and `EVAL.md` are unchanged. `judge.v1` stays.
- **Plan:** averages come from `rank_metric`, single matches only when asked for. Look past a metric's name. Measure both sides of a relation, and the
  principles and their result for a verdict. Use the same metrics for both teams. Cover every part before adding a second metric.
- **Draft:** show two facts side by side without a link. Give each team a fact. Don't refuse when a fact answers part of the question.
- **Menu** (`Tools.menu`): it now marks the match that averages leave out, which v1 never told the planner, and metrics only the men have. It
  lists the metrics of each principle, from `STRIP_ROWS` and `SHAPE_METRICS` in stage 3. That puts goals under attack quickly.
## Files added
- `ai/canada_style/ask/`: `index.py`, `tools.py`, `answer.py`, `check.py`, `evaluate.py`, `model_calls.py` (not in the
  spec's list: gate, prices, cap and log), `config.yaml`, `prompts/`, `library/`, `cache/README.md`, `README.md`
- `tests/canada_style/`: `conftest.py`, `test_ask_{library,check,answer}.py`, `fixtures/ask/` (`adversarial.yaml` is new)
## Commands that work (exit 0, no API key)
`make canada`, `make canada-test`, `make canada-answers DRY_RUN=1`, `bash scripts/check_docs.sh`, `bash scripts/check_tests.sh`
## Outputs
- `ask/library/sources.yaml`: 49 (38 outside documents, 11 notes). `ask/library/passages.jsonl`: 229 (47 outside, 182 from notes)
- `ask/EVAL.md`: 20 answers, from the v1 prompts. `ask/claim_marks.yaml`: nothing marked. `output/answers.json` does not exist yet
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
- **Known gaps refuse in code, whatever is picked.** Of the 20 open questions only r1 to r4 match. The holdouts were not tried.
## Whose voice counts (Tyler's request with gate A)
- `library/voices.yaml` gives all 134 sentences a voice: 57 canada, 39 writer, 31 definition, 3 report, 3 notes, 1 opponent.
- **Search:** `WRITER_WEIGHT` in `index.py` (0.95) holds back the 11 passages that only offer writers' or opponents' views.
- **Code:** a writer's or opponent's view can't lead an answer if the evidence has a fact, a goal or a Canada sentence about the
  same team. If that is the main claim's only problem, the retry may swap it with a claim offered beside it. Left to the
  prompt: articles on the women's 2026 team, and a Canada sentence in the writer's own passage.
## Pending for Tyler
- Run `make canada-answers` with the new prompts. The dry run says about US$2.15. The first run cost US$0.80, plus US$1.17 logged for 20 calls
  with a bad key. It writes `EVAL.md` and `claim_marks.yaml` again, so the first run's versions then exist only in git.
- Read `METRIC_WORDS` in `tools.py` (how FIFA's metrics are worded). Their 64 definitions are still pending.
- `expected_passages`, approved at gate A after seeing the search results for the open questions. Holdouts were not searched:
  i1 `tsn-style-02`; i2 `tsn-style-01`; i3 `tsn-style-03`; i4 `tsn-style-04`; i5 `fifa-efi-explained-01`; i6 `tsn-style-05`;
  b1 `tsn-style-01`; b2 `tsn-marsch-vision-01`; b4 `tsn-style-02`; b5 `tsn-style-01`; b6 `tsn-world-cup-lessons-01`;
  b7 `tsn-style-01`. b3 and the e and r questions need none.
- **b1 and b6 miss the top five today**: 7 of the 9 open proposals are found. The summaries were not tuned to win them.
- **Thin evidence:** i4 (no page defines dynamic possession) and b6 (the men's weaknesses need another search by the plan).
## Library: left out
- Could not be opened: two Canada Soccer pages on Heiner-Møller's appointment (403), MLSsoccer on the September 2024
  win over the USA (504), The Analyst on the Copa América 2024 semi-finals (403). Elite Soccer: only the free part was read.
- Not indexed, because they are copies: `epv.md`, `obso.md`, `skillcorner_progressive_passing.md`.
## What the next stage would trip over
- **`answers.json` cannot exist before all 25 questions have run.** The contract needs `passage_in_top_5`,
  `numbers_matched` and a score over five refusals, and one refusal is a holdout. It will hold nine answers, the number marked `publish`.
- **fastembed is 0.10.1, not 0.4.2.** 0.4.2 conflicts with `pdfplumber` over Pillow. `requires-python` is now `>=3.12,<3.13`,
  because no version resolves for 3.13 beside `socceraction`.
- **The call log is `ask/cache/ops_model_call.jsonl`**, not a table. The cap is counted from it, by UTC day. Commit it after a run.
- **Known gaps are matched by words in the question** (`GAPS`), written with the questions in view. The refusal score partly measures them.
  "How does Canada play under Stoney?" is refused too, although articles describe it.
- **Editing a summary means editing `sentences.yaml` and `voices.yaml` too** (voices go by order), then `uv run python -m ai.canada_style.ask.index`. It stops if they differ.
- **"Reported" follows the passage text.** Any 2026 article that mentions the women needs it, also in a claim about both teams.
