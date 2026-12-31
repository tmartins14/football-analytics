# Canada run state

Contract version: 1.0.0

| Stage | Branch | Commit | Builder | Checker | PR | Open gates |
| --- | --- | --- | --- | --- | --- | --- |
| setup | `claude/canada-00-setup` | c1b9534 | n/a | n/a | https://github.com/tmartins14/football-analytics/pull/41 | none |
| 1 | `claude/canada-01-facts-table` | b8c62fc | done | PASS | https://github.com/tmartins14/football-analytics/pull/42 | none |
| 1b | `claude/canada-01b-paris-2024` | 086e5fe | renaming functions | PASS, recheck due | https://github.com/tmartins14/football-analytics/pull/43 | none |

Left out for lack of data: none

Next action: wait for the stage 1b rename builder, run the checker again, then start stage 2 from stage 1b.

Decisions by Tyler:

- 2026-12-31: Python functions in the Canada project use snake_case, as the stage 1 spec says. This overrides the camelCase rule in the global CLAUDE.md for this project.

Spec questions waiting for Tyler:

- Before 3: the checker must confirm the shape reading before `block_shapes.json` is written, but it runs after the builder, and the spec and contracts give the answer.
- Before 4: gate A falls mid-stage, and the fixed builder message has no place for the approval or a resume.
- Before 4: if 1b is skipped, stage 4 still requires a Paris 2024 answer.
- Before 5: some mockup copy holds numbers that no output file carries.
- Stage 4 (suggestion): no stage fills in the 64 pending metric definitions. Stage 4 reads the FIFA pages, so it could.
