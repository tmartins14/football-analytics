# Canada run state

Contract version: 1.0.0

| Stage | Branch | Commit | Builder | Checker | PR | Open gates |
| --- | --- | --- | --- | --- | --- | --- |
| setup | `claude/canada-00-setup` | c1b9534 | n/a | n/a | https://github.com/tmartins14/football-analytics/pull/41 | none |
| 1 | `claude/canada-01-facts-table` | b8c62fc | done | PASS | https://github.com/tmartins14/football-analytics/pull/42 | none |

Left out for lack of data: none

Next action: Tyler answers the "Before 1b" question below. Then create `claude/canada-01b-paris-2024` from stage 1 and start its builder.

Spec questions waiting for Tyler:

- Before 1b: 1b lets unreadable values be rejected, but stage 1 tests that every metric exists for both teams in every match.
- Before 3: the checker must confirm the shape reading before `block_shapes.json` is written, but it runs after the builder, and the spec and contracts give the answer.
- Before 4: gate A falls mid-stage, and the fixed builder message has no place for the approval or a resume.
- Before 4: if 1b is skipped, stage 4 still requires a Paris 2024 answer.
- Before 5: some mockup copy holds numbers that no output file carries.
