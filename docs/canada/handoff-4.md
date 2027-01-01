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

## How claims are checked (third build)

- **Facts and goals:** the draft gives an ID and a phrasing (`rank`, `number`, `against_opponents`...). `tools.py` writes the
  sentence. Anything else that cites a fact is blocked, true or not. The real data gives 1,412 sentences, all under 280 characters.
- **Passages:** free text, but only words in `PLAIN_WORDS`, names in the cited passage and a few fixed phrasings.
- **Adversarial set:** 264 false claims blocked and 32 true passage claims saved, with a judge that approves everything.
- **Left to the judge:** descriptions in plain words ("Canada is a pressing power"), and a wish given to the wrong person.

## Pending: gate A

- Approve the questions: set `approved_by: Tyler` in `questions.yaml`.
- Approve the library, models, prices and US$5 cap: set `approved_by: Tyler` in `config.yaml`. Since the first check, 36 of
  the 38 outside summaries are rewritten and six FIFA dates are filled in (11 Nov 2022).
- Read the new `draft.v1.md` and `judge.v1.md`. The estimate for the 20 open questions is about US$2.27.
- Read the fixed sentences. They put FIFA's metrics into words, and the 64 metric definitions are still pending. The words are
  in `METRIC_WORDS` in `tools.py`, and examples in `test_python_writes_the_sentence`.
- Set `expected_passages` in `questions.yaml`. Proposals, made after seeing the search results for the open questions.
  Holdouts were not searched: i1 `tsn-style-02`; i2 `tsn-style-01`; i3 `tsn-style-03`; i4 `tsn-style-04`; i5 `fifa-efi-explained-01`; i6 `tsn-style-05`;
  b1 `tsn-style-01`; b2 `tsn-marsch-vision-01`; b4 `tsn-style-02`; b5 `tsn-style-01`; b6 `tsn-world-cup-lessons-01`;
  b7 `tsn-style-01`. b3 and the e and r questions need none.
- **i3 and b6 miss the top five today**: 7 of the 9 open proposals are found. The summaries were not tuned to win them.

## Library: left out

- Could not be opened: two Canada Soccer pages on Heiner-Møller's appointment (403), MLSsoccer on the September 2024
  win over the USA (504), The Analyst on the Copa América 2024 semi-finals (403).
- Three of the 14 notes are byte-for-byte copies, so 11 are indexed: `epv.md`, `obso.md`, `skillcorner_progressive_passing.md`.
- Only the free part of the Elite Soccer page was read. Total Football Analysis is dated by its page data, 1 July 2024.

## What the next stage would trip over

- **`answers.json` cannot exist before all 25 questions have run.** The contract needs `passage_in_top_5`,
  `numbers_matched` and a score over five refusals, and one refusal is a holdout. It will hold nine answers, the number marked `publish`.
- **fastembed is 0.10.1, not 0.4.2.** 0.4.2 conflicts with `pdfplumber` over Pillow. `requires-python` is now `>=3.12,<3.13`,
  because no version resolves for 3.13 beside `socceraction`.
- **The first search downloads** the embedding model (67 MB) and DuckDB's `fts` extension. No test downloads the model.
- **The call log is `ask/cache/ops_model_call.jsonl`**, not a table. The cap is counted from it, by UTC day. Commit it after a run.
- **Known gaps are matched by words in the question** (`GAPS`), written with the questions in view. The refusal score partly measures them.
- **Claims about facts read alike**, because Python writes them. **A word missing from `PLAIN_WORDS` blocks a true claim.**
- **Ranks count from the highest number, and ties share the better rank**, as in stage 3.
- **"Reported" follows the passage text.** Any 2026 article that mentions the women needs it, also in a claim about both teams.
