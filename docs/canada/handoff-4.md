# Handoff: stage 4, Ask the Match (up to gate A)

No model was called. Everything below was tested with recorded fake replies.

## Files added

- `ai/canada_style/ask/`: `index.py`, `tools.py`, `answer.py`, `check.py`, `evaluate.py`, `model_calls.py` (not in the
  spec's list: gate, prices, cap and log), `config.yaml`, `prompts/{plan,draft,judge}.v1.md`, `library/`, `cache/README.md`, `README.md`
- `tests/canada_style/`: `conftest.py`, `test_ask_{library,check,answer}.py`, `fixtures/ask/`
- Changed: `Makefile`, `pyproject.toml`, `uv.lock`, `ai/canada_style/README.md`

## Commands that work (exit 0, no API key)

`make canada`, `make canada-test`, `make canada-answers DRY_RUN=1`, `bash scripts/check_docs.sh`, `bash scripts/check_tests.sh`

## Outputs

| Output | Rows |
|---|---|
| `ask/library/sources.yaml` | 49: 38 outside documents, 11 notes |
| `ask/library/passages.jsonl` | 229: 47 outside, 182 from notes |
| `output/answers.json`, `ask/EVAL.md`, `ask/claim_marks.yaml` | do not exist yet |

## Pending: gate A

- Approve the questions: set `approved_by: Tyler` in `questions.yaml`.
- Approve the library, models, prices and US$5 cap: set `approved_by: Tyler` in `config.yaml`.
- Set `expected_passages` in `questions.yaml`. Proposals, made after seeing the search results for the open questions.
  Holdouts were not searched:
  i1 `tsn-style-02`; i2 `tsn-style-01`; i3 `tsn-style-03`; i4 `tsn-style-04`; i5 `fifa-efi-explained-01`; i6 `tsn-style-05`;
  b1 `tsn-style-01`; b2 `tsn-marsch-vision-01`; b4 `tsn-style-02`; b5 `tsn-style-01`; b6 `tsn-world-cup-lessons-01`
  (not in its top five today); b7 `tsn-style-01`. b3 and the e and r questions need none.

After gate A: run, freeze the prompts, run the holdouts once, mark the claims, approve the answers.

## Library: left out

- Could not be opened: two Canada Soccer pages on Heiner-Møller's appointment (403), MLSsoccer on the September 2024
  win over the USA (504), The Analyst on the Copa América 2024 semi-finals (403).
- Three of the 14 notes are byte-for-byte copies, so 11 are indexed: `epv.md` = `xt_v_vaep_comp.md`, `obso.md` =
  `wide_open_spaces.md`, `skillcorner_progressive_passing.md` = `brefeld.md`. The first two names promise other content.
- Only the free part of the Elite Soccer page was read.

## What the next stage would trip over

- **`answers.json` cannot exist before all 25 questions have run.** The contract needs `passage_in_top_5`,
  `numbers_matched` and a score over five refusals, and one refusal is a holdout.
- **Nine questions are marked `publish`**, so the file will hold nine answers, not ten.
- **fastembed is 0.10.1, not 0.4.2.** 0.4.2 conflicts with `pdfplumber` over Pillow. `requires-python` is now `>=3.12,<3.13`,
  because no version resolves for 3.13 beside `socceraction`.
- **The first search downloads** the embedding model (67 MB) and DuckDB's `fts` extension. Two tests marked
  `integration` may install `fts`. No test downloads the model.
- **The call log is `ask/cache/ops_model_call.jsonl`**, not a table. The cap is counted from it, by UTC day. Commit it after a run.
- **Known gaps are matched by words in the question** (`GAPS` in `tools.py`). The patterns were written with the question
  list in view, so the refusal score partly measures them.
- **The number check does not know which metric a number belongs to** when a claim cites several. The judge has to catch that.
- **Editing a prompt changes its hash**, so saved answers no longer match and are made again.
