# cache

Written by `make canada-answers` and kept in git. Empty until gate A is approved.

- `plan-<hash>.json`: the lookups a model chose for a question
- `answer-<hash>.json`: a finished answer, its evidence, and every attempt with the reasons claims failed
- `ops_model_call.jsonl`: one line per model call. The daily cap is counted from it, so do not delete it
- `holdout_run.json`: written when the holdout questions start, because they run once
