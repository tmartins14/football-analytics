# ask

Answers questions about what Canada intends and what happened, and cites every claim. Answers are saved, so
the public page never calls a model. The spec is `docs/specs/canada-04-ask-the-match.md`.

**Status: all 25 questions have run, the holdouts once, and the prompts are frozen at v3.** `EVAL.md` has the scores. The search target was missed. In `claim_marks.yaml`, 25 number entries wait for stage 4c, and none of the nine answers in `output/answers.json` is approved yet.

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
   The menu it gets names the metrics for each principle, those only the men have, and the match the averages leave out.
2. **Gather**: Python runs them. Text comes from the library, numbers from the facts and goals tables.
3. **Draft**: a model picks one to four finished sentences by evidence ID and name, or names a reason for not
   answering. It never writes a claim. There are two kinds of sentence:
   - About a fact or a goal, such as `rank`. `tools.py` writes it, with the number, team, metric and rank in it.
     If it rests on several men's matches, it also says that the Qatar match is left out (`_without`).
   - About a passage, such as `s1`. It stands in the library and is listed in `library/sentences.yaml`.
4. **Check** (`check.py`): a claim has to be, word for word, a sentence that the one thing it cites offers. Its
   numbers and the wording rules are then checked again.
5. **Judge**: a second model sees one claim and its evidence, and checks numbers, teams, metrics, ranks and words. It
   does not see the question, so it can't say whether a true claim answers it.
6. A failed claim gets one retry with the reasons, then it is dropped. The main claim has its own field. If it
   fails, the retry has to fix it or give a new one. Leaving it out, or moving up a claim that was offered beside
   it, makes the answer `not_measured`. The one exception is under "Whose voice counts". A main claim that passed stays if the retry changes it or leaves it out.
   If the retry returns `not_measured`, the whole answer is dropped, also when the main claim had passed.

`tools.py` also lists known gaps, such as pressing data for the women's 2026 team. A question that matches one
is never answered: every claim is blocked, whether it cites a fact, a goal or an article. What the page shows as missing comes from `REASONS`.

To offer another sentence about an article, write it into the summary in `sources.yaml`, compare it with the page,
add it to `sentences.yaml`, give it a voice in `voices.yaml` and rebuild the passages. The rules are at the top of both files. To offer another
sentence about a fact, add it in `tools.py`.

## Whose voice counts

Tyler asked that Canada's coaches and Canada Soccer weigh more than journalists. `library/voices.yaml` gives each
sentence a voice: `canada`, `definition`, `writer`, `opponent`, `report` or `notes`. It is used in three places:

- **Search:** a passage that only offers `writer` or `opponent` sentences has its score multiplied by `WRITER_WEIGHT`
  (0.95, in `index.py`). One that both searches put first then scores as if both had put it fourth. All other passages
  count in full, so definitions and notes are not held back.
- **Draft:** the model sees each voice. `draft.v3.md` tells it to prefer Canada's voices on what Canada wants and facts on
  what happened, and to use a writer's view as support or when nothing else answers.
- **Code** (`lead_problems` in `check.py`): a `writer` or `opponent` sentence can't be the main claim when the evidence
  has a fact, a goal or a `canada` sentence about the same team. It can stand beside one. If this is the main claim's only
  problem, the retry may swap it with a claim that was offered beside it.

Two cases are left to the prompt. An article about the women's 2026 team may lead, because that team has no measurements.
And a `canada` sentence in the same passage does not count, because its neighbours could then never lead.
The rule compares teams, not topics: it can't tell whether the Canada sentence answers the question.

## Cost

- `model_calls.py` is the only code that reaches a model. It refuses until `approved_by` is `Tyler` in both
  `questions.yaml` and `config.yaml`, and `ANTHROPIC_API_KEY` is set.
- Before each call it adds today's logged cost (UTC) to the most the call could cost. If that passes the cap in
  `config.yaml`, the run stops.
- Every call is one line in `cache/ops_model_call.jsonl`. To query it:
  `uv run python -c "import duckdb; duckdb.sql(\"select step, count(*), sum(cost_usd) from 'ai/canada_style/ask/cache/ops_model_call.jsonl' group by 1\").show()"`
- An answer is saved under a hash of its question, evidence, prompts and models. The same hash makes no call.

## Changing a prompt

A version that has been used in a real run is never edited, because saved answers and the call log name it. Copy it to
the next number and name that in `config.yaml`. The next run then makes new calls and writes `EVAL.md` and
`claim_marks.yaml` again, so commit the last run first. Write rules for a kind of question, never for one test question.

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
