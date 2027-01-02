# SPEC: canada-04c-proofs

Stage 4c of `canada-00-run`. Runs after stage 4b and before stage 5.

## Goal

The analysis stays clean, with no proof beside its claims. A last section on the page, "The proof behind each claim", lists every claim with its proof next to it: the exact data, and how the data became the number.

One file, `proofs.json`, feeds that section. It is also the project's claim log.

## Which claims are listed

- Every claim in the published Ask the Match answers
- The evidence line of each scorecard verdict, for the men and the women
- Every Canada rank shown in a `rankStrip`
- Canada's and the opponents' averages in the shape and width charts
- The three optimal width sentences from stage 4b
- The reason given for each key moment

A claim without a proof fails the build. A refused question has no claim, so it is not listed. A claim used in several places is listed once, with every place it appears. A chart has no sentence, so Python writes one for each number it shows.

## What a proof shows

In this order, leaving out what does not apply:

1. **The claim**, word for word
2. **The match values:** opponent, value, and a link to the page of FIFA's report
3. **What was left out, and why:** the Qatar match, with its value
4. **The calculation**, written out: `(6 + 10 + 7 + 6) ÷ 4 = 7.25`
5. **The rank:** all teams in order with their values, Canada marked, and which end is 1st
6. **The checks:** what was compared with what, and the result
7. **The source and data version**

| Type of claim | Steps 2 to 5 show |
| --- | --- |
| One match | The value and its page |
| Average | The match values and the sum |
| Average with a rank | The same, and the list of teams |
| Share of a total | The counts, the totals and the division |
| Adjusted for possession | Each match's count and possession share, and the formula |
| Canada against opponents | Both sides' match values and both sums |
| Count of goals | Each goal, with its match and how it started |
| Key moment | Each action's gain in Canada's chance of scoring, in order, with the pick marked |
| Article or FIFA definition | Publisher, title, date and link, and who checked it. No quote beyond what the claim already uses |

## Honest labels

Each value carries one of these, and the page shows it in words:

| Status | Meaning |
| --- | --- |
| Matches FIFA's report | Code compared it with the PDF page |
| From FIFA's report | Code read it from the PDF, and there is no second source |
| From a public dataset, not compared | Most other teams' values in the men's ranks |
| From StatsBomb's event data | Goals and key moments |
| Differs, or can't be read | The PDF gives another value, or none that code can read |

- A rank is never shown as fully checked while other teams' values are not compared.
- The AI judge's verdict is shown as "An AI checked this sentence against its evidence". It is not called proof.
- Acceptance is shown as it happened: "Read by Tyler" or "Accepted because the code match passed", with the date. Nothing is shown if nobody has accepted it.

## Files

```
ai/canada_style/proofs.py                builds and checks every proof
ai/canada_style/output/proofs.json
ai/canada_style/verify_fifa.py           also compares every men's metric a claim uses
ai/canada_style/ask/claim_marks.yaml     gains `method` and `marked_on` per claim
ai/canada_style/ask/evaluate.py          keeps the two new fields, changes nothing else
tests/canada_style/test_proofs.py
```

## Rules

- Python builds every proof from the facts table, the committed CSVs and the saved answers. No model writes or checks any of it, and this stage makes no model call.
- Python recomputes each number from the match values in its own proof. If the result differs from the claim, the build stops.
- The prompts, the saved answers, the metrics menu and the facts table do not change.
- `method` is `read` or `code_match`. Only Tyler's own decision is recorded. The 24 entries marked on 2027-01-02 are `read`.
- If a PDF value can't be read or differs, the proof says so and the handoff lists it. Never drop it quietly.
- From now on, a judge call is logged with the claim's text. Older rows stay as they are.

## Output

`proofs.json` follows `#/$defs/proofs`. Each proof has:

- `id`, `claim`, `type`, `team_set` and `appears_in`, the list of places that use it
- `values`: match, opponent, value, unit, status, source link and page
- `excluded`: the same fields, plus the reason
- `calculation`: the formula as text, and its result
- `ranking`: every team in order, its value and its status, and which end is 1st
- `checks`: each check, its result and its date
- `accepted`: method and date, or null
- `data_version`: run ID, commit and source hashes

The other output files keep their shape. The page build looks up every claim it shows by its exact text and place, and fails if one has no proof.

## On the page (stage 5)

- One section at the very end of the page, "The proof behind each claim".
- The analysis above it shows claims without proofs, buttons or reference numbers. One line near the top says that every claim is proven at the end of the page, and links there.
- Claims are grouped under the heading of the section they come from, in page order. A claim used more than once sits under the first and names the others.
- On a wide screen, each row has the claim on the left and its proof on the right. On a phone, the proof sits directly under its claim.
- The calculation, or the source for an article claim, and the checks are always visible. "See the data" opens the match values, what was left out and the rank. It is closed at first.
- The full team list stays behind a second button, such as "See all 48 teams".
- The section follows the page's own Men and Women labels, and lists both teams whatever the switch shows.
- Works by keyboard and at 340 px, and screen readers hear whether a part is open.
- The page displays the proof and computes nothing.

## Out of scope

Comparing all 104 men's reports with FIFA's PDFs, new claims, new charts, and any change to the answers.

## Verification

```bash
make canada-verify
uv run python -m ai.canada_style.proofs
make canada-test
make canada-answers DRY_RUN=1
bash scripts/check_docs.sh
bash scripts/check_tests.sh
```

- All exit 0.
- A test changes one match value and shows that the build stops. Another removes a proof and shows the same.
- The high press proof holds 6, 10, 7 and 6, leaves out 8 for Qatar, and gives 7.25 and 5th of 48.
- The checker recomputes ten proofs by hand from the PDF pages, covering every type that has one.

## Pull request

Branch `claude/canada-04c-proofs`, based on stage 4b, with a list of what was not verified and the `docs/task-history/` entry.

## Effect on stage 4

The 21 number claims are marked after this stage, with their proofs open, instead of now. Until then the "Claims supported" score stays pending and no answer is approved. The stage 4 checker lists both as waiting for Tyler, and stage 4b can start. Stage 5 still needs both done.
