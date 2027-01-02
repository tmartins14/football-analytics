# SPEC: canada-00-run

One Claude Code session runs the whole Canada build. The main session coordinates. Subagents build and check. Tyler decides at four gates.

## Goal

Specs 01, 01b, 02 to 04, 04b, 04c and 05 built in order, each checked by an agent that did not write it, with no drift from the specs, contracts or mockup.

## The coordinator's job

The main session **does not write product code.** For each stage it:

1. Reads `docs/canada/RUN-STATE.md`. If the file exists, resume from it.
2. Runs `shasum -a 256 -c docs/specs/canada-LOCK.sha256`. If a locked file changed, stop and tell Tyler which one.
3. Creates the stage branch from the previous stage's branch.
4. Starts `canada-builder` with the stage message below, and waits for it.
5. Starts `canada-checker` with the check message below, and waits for it.
6. On PASS: opens the pull request, updates `RUN-STATE.md`, and moves on or stops at a gate.
7. On FAIL: sends the checker's findings, word for word, to a **new** builder. After two failures on one stage, stop and report.

Run one stage at a time, in the same checkout. Do not use `isolation: worktree`: a worktree branches from the default branch, so it would not contain the earlier stages.

## Stages

| Stage | Spec | Repo | Branch | Based on |
| --- | --- | --- | --- | --- |
| 1 | `canada-01-facts-table` | football-analytics | `claude/canada-01-facts-table` | `claude/canada-00-setup` |
| 1b | `canada-01b-paris-2024` | football-analytics | `claude/canada-01b-paris-2024` | stage 1 |
| 2 | `canada-02-key-moments` | football-analytics | `claude/canada-02-key-moments` | stage 1b |
| 3 | `canada-03-visuals` | football-analytics | `claude/canada-03-visuals` | stage 2 |
| 4 | `canada-04-ask-the-match` | football-analytics | `claude/canada-04-ask-the-match` | stage 3 |
| 4b | `canada-04b-width-and-press` | football-analytics | `claude/canada-04b-width-and-press` | stage 4 |
| 4c | `canada-04c-proofs` | football-analytics | `claude/canada-04c-proofs` | stage 4b |
| 5 | `canada-05-page` | tylermartins.com | `claude/canada-05-page` | `main` |

Stage 1b is the only stage that may be skipped. If it returns BLOCKED or fails twice, tell Tyler, base stage 2 on stage 1, and carry on with the women's data as `null`.

Each pull request targets the branch it is based on. Tyler merges in order with normal merge commits, not squash, so later branches stay clean.

## Gates

Subagents cannot ask Tyler questions, so only the coordinator does. At a gate, ask once, list exactly what is needed, and stop.

| Gate | When | What Tyler does |
| --- | --- | --- |
| A | Before stage 4 makes any API call | Approves the 25 questions, the library list, the model settings and the US$5 daily cap |
| B | End of stage 3 | Approves the chart screenshots by eye |
| C | After stage 3 is merged | Publishes `footballd3` 0.1.5 from a real terminal |
| D | Before the page goes live | Finishes the release checklist |

**No manual data.** Tyler does not tag, transcribe or type in any match data. If a source can't be read by code, that analysis is left out and listed in the handoff.

If Tyler is slow at gate B or C, carry on with stage 4. Stage 5 needs C.

## Messages to subagents

A subagent starts with no memory of this session. Send these messages with the blanks filled and nothing else. Do not summarise the spec for it.

**Builder**

> Build stage [N]. Your only instructions are `docs/specs/[spec].md`, `ai/canada_style/contracts/`, and this repo's CLAUDE.md. Branch: `[branch]`, already checked out. Previous stage's handoff: `docs/canada/handoff-[N-1].md`. If this is a retry, the checker's findings are: [paste]. Finish by writing `docs/canada/handoff-[N].md` and returning your report.

**Checker**

> Check stage [N] on branch `[branch]` against `docs/specs/[spec].md` and `ai/canada_style/contracts/`. Compare with `[base branch]`. You have not been told what the builder claims. Run every command yourself.

## What prevents drift

| Risk | Guard |
| --- | --- |
| A later stage reinterprets the plan | Specs and contracts are locked by hash |
| Data shapes slowly change | Every output is validated against one schema file, by both the writer and the reader |
| Numbers shift | Control values are repeated in the contracts and tested in stages 1, 1b, 3, 4, 4b, 4c and 5 |
| A builder grades itself | A separate checker reruns everything and never sees the builder's report |
| Long sessions forget | Each stage starts with fresh context; state lives in files |
| The page stops matching the plan | Stage 5 is compared with `docs/specs/canada-mockup/` section by section |

If a spec is wrong or contradicts another, nobody works around it. The builder returns BLOCKED, the coordinator asks Tyler, Tyler edits the spec, and the coordinator records the reason in `docs/canada/CHANGES.md` and regenerates the lock.

## RUN-STATE.md

Rewrite it after every step:

```
Contract version:
Stage | Branch | Commit | Builder | Checker | PR | Open gates
Left out for lack of data:
Next action:
```

## Release checklist (gate D)

- [ ] The automatic comparison with FIFA's PDFs passes
- [ ] The shape readings passed both independent checks, or the shape section is hidden
- [ ] Every published answer passed the checker, and Tyler has read each one
- [ ] Every placeholder in square brackets is gone
- [ ] Source credits and licences are visible
- [ ] Tyler has looked at the page on his phone

## Hard limits

- Never push to `main`, merge a pull request, publish a package or deploy.
- Never edit files protected by CLAUDE.md. If a workflow change is needed, propose it in a pull request labelled `needs-ceo`.
- Never fill in anything reserved for Tyler, even as an example. That now means only his approvals.
- Never print or commit an API key.

## Done

All pull requests are open and passed by the checker, `RUN-STATE.md` lists only human items, and the final message to Tyler gives the PR links, what is pending, and everything not verified.
