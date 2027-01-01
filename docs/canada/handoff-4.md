# Handoff: stage 4, Ask the Match (up to gate A)
No model was called. Everything below was tested with recorded fake replies.
## Files added
- `ai/canada_style/ask/`: `index.py`, `tools.py`, `answer.py`, `check.py`, `evaluate.py`, `model_calls.py` (not in the
  spec's list: gate, prices, cap and log), `config.yaml`, `prompts/{plan,draft,judge}.v1.md`, `library/`, `cache/README.md`, `README.md`
- `tests/canada_style/`: `conftest.py`, `test_ask_{library,check,answer}.py`, `fixtures/ask/` (`adversarial.yaml` is new)
- Changed: `Makefile`, `pyproject.toml`, `uv.lock`, `ai/canada_style/README.md`

## Commands that work (exit 0, no API key)
`make canada`, `make canada-test`, `make canada-answers DRY_RUN=1`, `bash scripts/check_docs.sh`, `bash scripts/check_tests.sh`
## Outputs
- `ask/library/sources.yaml`: 49 (38 outside documents, 11 notes). `ask/library/passages.jsonl`: 229 (47 outside, 182 from notes)
- `output/answers.json`, `ask/EVAL.md` and `ask/claim_marks.yaml` do not exist yet

## How claims are checked (fourth build, with fixes)
- **The model never writes a claim.** It gives an evidence ID and a sentence name, and code copies the sentence. `tools.py`
  writes the ones about facts and goals (1,412). `library/sentences.yaml` (new, not in the spec's list) holds the 134 about
  passages. Any other text is blocked. What is `missing` comes from a fixed list too, `REASONS` in `tools.py`.
- **Main claim:** it has its own field. If it fails, the retry must fix it or give a new one that passes. Leaving it out, or
  moving up a claim the first draft offered beside it, gives `not_measured`.
- **Tests, with a judge that approves everything:** 273 false claims and 32 true ones in a model's words are blocked, and all
  134 library sentences are saved.
- **Limits of the judge:** the spec shows it only the claim and its evidence. So it can't say whether a claim answers the question,
  and it can't compare a sentence with the web page. The first rests on the draft prompt and the claim marks, the second on gate A.
- **Known gaps refuse in code, whatever is picked.** Of the 20 open questions only r1 to r4 match. The holdouts were not tried.

## Pending: gate A
- Approve the questions: set `approved_by: Tyler` in `questions.yaml`.
- Approve the library, models, prices and US$5 cap: set `approved_by: Tyler` in `config.yaml`. Read `library/sentences.yaml` first:
  its 134 sentences are all an article or note can add to an answer. 131 come from 47 outside passages, 3 from two notes.
- All 131 were read again for one match or group told as something wider. Six were reworded, one each in `tsn-style-03`,
  `si-what-if-01`, `mls-marsch-start-01`, `cbc-set-pieces-01`, `tsn-stoney-clinical-01` and `fifa-olympic-press-01`.
- All 131 were then checked for when, which match, who and whose view. Five were reworded (`tfa-copa-2024-01` 2, `espn-copa-2024-01` 1, `goal-morocco-2026-01` 2).
- Pages compared on 2027-01-01: all 38 outside pages opened, 131 sentences compared. All 38 summaries were rewritten: 3 statements
  that their page did not support are gone, and 1 moved to the page that says it. Sentences with statistics, ranks or causes stay searchable but can't be picked.
- Read the new `draft.v1.md` and `judge.v1.md`. The estimate for the 20 open questions is about US$2.15.
- Read `METRIC_WORDS` in `tools.py` (how FIFA's metrics are worded). Their 64 definitions are still pending.
- Set `expected_passages` in `questions.yaml`. Proposals, made after seeing the search results for the open questions.
  Holdouts were not searched: i1 `tsn-style-02`; i2 `tsn-style-01`; i3 `tsn-style-03`; i4 `tsn-style-04`; i5 `fifa-efi-explained-01`; i6 `tsn-style-05`;
  b1 `tsn-style-01`; b2 `tsn-marsch-vision-01`; b4 `tsn-style-02`; b5 `tsn-style-01`; b6 `tsn-world-cup-lessons-01`;
  b7 `tsn-style-01`. b3 and the e and r questions need none.
- **b1 and b6 miss the top five today**: 7 of the 9 open proposals are found. The summaries were not tuned to win them.
- **Open questions with thin evidence:** i4 (no page defines dynamic possession) and b6 (a search for the question finds sentences on
  the women's final third; the men's weaknesses need another search by the plan). The other 18 have sentences or a fixed reason.
## Library: left out
- Could not be opened: two Canada Soccer pages on Heiner-Møller's appointment (403), MLSsoccer on the September 2024
  win over the USA (504), The Analyst on the Copa América 2024 semi-finals (403). Elite Soccer: only the free part was read.
- Three notes are byte-for-byte copies and not indexed: `epv.md`, `obso.md`, `skillcorner_progressive_passing.md`.
## What the next stage would trip over
- **`answers.json` cannot exist before all 25 questions have run.** The contract needs `passage_in_top_5`,
  `numbers_matched` and a score over five refusals, and one refusal is a holdout. It will hold nine answers, the number marked `publish`.
- **fastembed is 0.10.1, not 0.4.2.** 0.4.2 conflicts with `pdfplumber` over Pillow. `requires-python` is now `>=3.12,<3.13`,
  because no version resolves for 3.13 beside `socceraction`.
- **The first search downloads** the embedding model (67 MB) and DuckDB's `fts` extension. No test downloads the model.
- **The call log is `ask/cache/ops_model_call.jsonl`**, not a table. The cap is counted from it, by UTC day. Commit it after a run.
- **Known gaps are matched by words in the question** (`GAPS`), written with the questions in view. The refusal score partly measures them.
  "How does Canada play under Stoney?" is refused too, although articles describe it.
- **Editing a summary means editing `sentences.yaml` too**, then `uv run python -m ai.canada_style.ask.index`. It stops if they differ.
- **"Reported" follows the passage text.** Any 2026 article that mentions the women needs it, also in a claim about both teams.
