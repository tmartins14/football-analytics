# SPEC: canada-05-page

Stage 5 of `canada-00-run`. Work happens in `tylermartins.com`. Read that repo's CLAUDE.md, AGENTS.md and DESIGN.md first; they apply here in full.

## Goal

One page at `/football/canada` that matches the mockup and draws everything from the validated output files.

## Before starting

- `footballd3` 0.1.5 is on npm (gate C). Check with `npm view footballd3 version`. If it isn't, return BLOCKED.
- Stages 1 to 4, 4b and 4c passed the checker.

## The mockup is the reference

`docs/specs/canada-mockup/` in football-analytics holds the page source and screenshots. Match its order, headings, layout and density. Where it uses a raw value, use the site's existing token.

| Order | Section | Data |
| --- | --- | --- |
| 1 | Headline and lede | Copy from the mockup |
| 2 | The short answer | `scorecard.json` |
| 3 | Press, including how Canada presses | `rank_strips.json`, `style_detail.json` |
| 4 | Attack quickly | `rank_strips.json` |
| 5 | Stay compact, including optimal width | `block_shapes.json`, `style_detail.json` |
| 6 | What was the key moment? | `moments.json` |
| 7 | Ask the Match | `answers.json` |
| 8 | How it was built | `run_manifest.json` |
| 9 | Questions worth asking next | Copy from the mockup |
| 10 | The proof behind each claim | `proofs.json` |

It is one page. Do not add routes for Ask the Match or the pipeline. The mockup's sample answers, and placeholders are not content: the real files replace them.

## Files

```
app/football/canada/page.tsx, content.mdx
components/canada/                 one component per section
content/canada.ts                  all page copy
lib/canada.ts                      loads and validates the data
data/canada/                       the eight JSON files, plus SOURCE.json
scripts/sync-canada-data.sh        copies the files from football-analytics
e2e/canada.spec.ts
```

Also: add `canada` to `lib/sections.ts`, add a card on the football index, and add a card on the AI index that links to `/football/canada#ask`.

## Data

- `sync-canada-data.sh` takes the path to football-analytics, copies the eight files and the schema, and writes `SOURCE.json` with the commit and each file's hash.
- `lib/canada.ts` validates every file against the schema at build time. An invalid file fails the build.
- Components never compute a rank, average or verdict. If a value isn't in the data, it isn't on the page.

## Behaviour

- **Key moment:** a button per goal, labelled with scorer, opponent and year, starting with Davies. All eight have a Play button. State above them that 2026 goals have no public action data. Mark close calls.
- **Shape:** buttons for high, mid and low block. If `block_shapes.json` is absent, hide the chart and show the compact verdict as not measured.
- **How Canada presses:** inside the Press section, `rankStrip` with the rows from `style_detail.json`. Say that passing lanes are not measured.
- **Optimal width:** inside the Stay compact section, the definition with its source link, `comparisonBars` for the three phases, and the three test sentences. Label it "with the ball", and label the shape chart "without the ball".
- **The proof behind each claim:** the last section. It follows "On the page" in `canada-04c-proofs`. The analysis above it shows no proofs, and a claim without a proof fails the build.
- These three additions are agreed differences from the mockup.
- **Ask the Match:** one question open at a time, starting with the first. Receipts are not shown here; they are in the last section. A `not_measured` answer is shown as clearly as any other. State that answers were generated ahead of time.
- **Men and women:** the table shows both. One switch above the Press section, "Men, 2026 World Cup" or "Women, Paris 2024", changes the text and charts in the next three sections. It starts on the men. The women's view always says the matches were before Casey Stoney and that no public data exists for the 2026 title win. If the women's data is `null`, remove the column and the switch, and say why in one sentence.

## Existing gaps to fix

- The top bar says "StatsBomb open data" everywhere. Let a route set its own source label; this page uses "FIFA Training Centre · StatsBomb". Other routes keep today's text.
- `lib/kits.ts` has no Canada kit. Add one with data color `#C8102E`, and choose a dark-mode value with at least 3:1 contrast on the dark surface. Keep it distinct from the brand rose. Extend the kit lookup without changing existing routes.
- The footer credits StatsBomb. Add FIFA Training Centre and the CC BY 4.0 dataset credit on this page.

## Quality bar

- Works at 340, 768 and 1,280 px, light and dark. Nothing scrolls sideways except the table on a phone.
- Every control works by keyboard, with a visible focus ring and a 44 px target.
- Every chart has a text equivalent.
- Its own page title, description and social image settings, following the pattern on existing pages.
- No request to any model or data API in the browser.

## Out of scope

Redesigning the site shell, changing other pages beyond the items above, new charts, analytics, and deployment.

## Verification

```bash
npm run lint
npm run build
make verify-deploy
npx playwright test e2e/canada.spec.ts
npx playwright test
```

`canada.spec.ts` checks:

- The ten sections appear in order.
- Every claim shown on the page is listed in the last section, and the high press proof shows 6, 10, 7 and 6.
- The high press rank is 5 and the goals rank is 34, read from the data and shown on the page.
- Each Ask the Match question opens, and one shows "Not measured".
- A deliberately invalid data file fails the build.
- No request leaves the site for a model or data API.

Attach full-page screenshots at 340 and 1,280 px in both themes, beside the mockup.

## Pull request

Include the screenshots, the source commit, every difference from the mockup with its reason, and the `docs/task-history/` entry.
