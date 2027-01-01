---
title: Canada stage 4, Ask the Match
status: in-progress
started: 2027-01-01
completed: ongoing
repo: football-analytics
area: ai/canada_style/ask
related_prs: []
related_docs: [docs/specs/canada-04-ask-the-match.md, docs/canada/handoff-4.md]
tags: [canada, rag, claude, evaluation, duckdb]
---

# Canada stage 4, Ask the Match

## Summary

A question answerer now finds text in a library and numbers in the facts table, drafts cited claims and checks each one. It was built and tested with recorded fake replies. No model has been called, because gate A is not approved.

## Context

Stages 1 to 3 produced the numbers and the charts. The page also needs short answers that set what the coaches say against what was measured, with a source for every claim.

## What was done

- `library/`: 38 outside documents, opened and summarised, plus 11 of Tyler's notes, as 229 passages.
- `index.py`: local embeddings and DuckDB keyword search, joined by reciprocal rank fusion.
- `tools.py`: the five lookups, and a list of known gaps.
- `answer.py`, `check.py`, `model_calls.py`: plan, gather, draft, check, judge, one retry, saved answers, daily cap and call log.
- `evaluate.py`: the four scores, `EVAL.md`, Tyler's claim marks, `answers.json` and the release check.

## Key decisions

- `model_calls.py` is not in the spec's file list. The gate, the prices, the cap and the log sit in one file, so no other code can reach a model.
- Passages carry no readings. A number that only an article states fails the check.
- Each lookup says what a claim may compare, and `check.py` reads whom the claim compares Canada with. Being above the opponent does not support "more than any other team" or "more than in any other match".
- A goal supports one comparison only: its key moment was the biggest swing before that goal.
- "Reported" and "Paris 2024, before Casey Stoney" depend on what a passage says, not on how it is filed.
- After the first check, all 38 outside summaries were compared with their pages, and 36 were rewritten.
- The cap adds the most the next call could cost, not a guess. The SDK's own retries are off, so every attempt is counted.
- The call log is a JSON Lines file in git, not a table in `canada.duckdb`. That database is ignored by git and can be deleted, which would reset the cap.
- The spec's fastembed 0.4.2 needs Pillow below 11, and `pdfplumber` needs 13. The project uses a newer fastembed. uv could only resolve it with Python limited to 3.12, which `.python-version` already sets.

## Outcome

Waiting for gate A. Then: the open questions, the holdouts once, Tyler's marks, and `answers.json`.

## Where to look for more

- `ai/canada_style/ask/README.md`
- What is pending, and what to approve: `docs/canada/handoff-4.md`
