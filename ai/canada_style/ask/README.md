# ask

Answers questions about what Canada intends and what happened, and cites every claim. Answers are saved, so
the public page never calls a model. The spec is `docs/specs/canada-04-ask-the-match.md`.

**Status: waiting for gate A.** No model has been called. `output/answers.json` and `EVAL.md` do not exist yet.

## Commands

| Command | What it does |
|---|---|
| `make canada-answers DRY_RUN=1` | Prints how many questions would run and what they could cost. Needs no key |
| `make canada-answers` | Runs the questions. The only command that calls a model |
| `uv run python -m ai.canada_style.ask.index` | Rebuilds `passages.jsonl` and the search index after a library change |
| `uv run python -m ai.canada_style.ask.index "a question"` | Shows the five passages the search finds |
| `uv run python -m ai.canada_style.ask.evaluate --release-check` | Fails until Tyler has approved every answer |

Run `make canada` first. The first search downloads the embedding model (67 MB) and DuckDB's `fts` extension.

## How a question is answered

1. **Plan** (`answer.py`): a model picks up to six lookups from the fixed list in `tools.py`. It can't write SQL.
2. **Gather**: Python runs them. Text comes from the library, numbers from the facts and goals tables.
3. **Draft**: a model picks one to four finished sentences by evidence ID and name, or names a reason for not
   answering. It never writes a claim. There are two kinds of sentence:
   - About a fact or a goal, such as `rank`. `tools.py` writes it, with the number, team, metric and rank in it.
   - About a passage, such as `s1`. It stands in the library and is listed in `library/sentences.yaml`.
4. **Check** (`check.py`): a claim has to be, word for word, a sentence that the one thing it cites offers. Its
   numbers and the wording rules are then checked again.
5. **Judge**: a second model sees one claim and its evidence, and checks numbers, teams, metrics, ranks and words. It
   does not see the question, so it can't say whether a true claim answers it.
6. A failed claim gets one retry with the reasons, then it is dropped. The main claim has its own field. If it
   fails, the retry has to fix it or give a new one. Leaving it out, or moving up a claim that was offered beside
   it, makes the answer `not_measured`. A main claim that passed stays if the retry changes it or leaves it out.
   If the retry returns `not_measured`, the whole answer is dropped, also when the main claim had passed.

`tools.py` also lists known gaps, such as pressing data for the women's 2026 team. A question that matches one
is never answered: every claim is blocked, whether it cites a fact, a goal or an article. What the page shows as missing comes from `REASONS`.

To offer another sentence about an article, write it into the summary in `sources.yaml`, compare it with the page,
add it to `sentences.yaml` and rebuild the passages. The rules are at the top of that file. To offer another
sentence about a fact, add it in `tools.py`.

## Cost

- `model_calls.py` is the only code that reaches a model. It refuses until `approved_by` is `Tyler` in both
  `questions.yaml` and `config.yaml`, and `ANTHROPIC_API_KEY` is set.
- Before each call it adds today's logged cost (UTC) to the most the call could cost. If that passes the cap in
  `config.yaml`, the run stops.
- Every call is one line in `cache/ops_model_call.jsonl`. To query it:
  `uv run python -c "import duckdb; duckdb.sql(\"select step, count(*), sum(cost_usd) from 'ai/canada_style/ask/cache/ops_model_call.jsonl' group by 1\").show()"`
- An answer is saved under a hash of its question, evidence, prompts and models. The same hash makes no call.

## Evaluation

1. After gate A, `make canada-answers` runs the 20 open questions and writes `EVAL.md` and `claim_marks.yaml`.
2. When the prompts are final, copy the hash that the dry run prints into `frozen_prompts` in `config.yaml`. The
   next run includes the five holdouts. They run once: after that, other prompts are refused.
3. Tyler marks each claim in `claim_marks.yaml`. Run the command again to score them. It makes no new calls.
4. `output/answers.json` is written once all 25 have run and `expected_passages` is set. An approval in it is kept
   only while that answer stays the same.

"Right passage in the top five" searches with the question itself and no filter. It does not use the model's query.

## Library

`library/sources.yaml` has one entry per document. Other people's writing is a summary in fresh words with at most
one quote of under 15 words. Match statistics are left out on purpose. Tyler's own notes are split into
passages of up to 150 words. An answer can show only what `library/sentences.yaml` lists, and the rest is there to
be found.

## Credits

The number check is adapted from `reconcile.py` and the judge's prompt from `judge.v3.md` in
[Matchproof](https://github.com/tmartins14/matchproof), MIT, Copyright (c) 2026 Tyler Martins.
