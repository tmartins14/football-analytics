# Changes to locked files

Each entry was approved by Tyler before the edit. The lock was regenerated in the same commit.

## 2026-12-31, before stage 1b

- **`docs/specs/canada-01b-paris-2024.md`:** a value missing from `fifa_pdf_oft24` passes the completeness test only if `rejected_rows` holds a matching row with the reason. `wc26_csv` keeps the strict test.
  - Why: 1b says to reject a value that can't be read, but stage 1's completeness test would then fail the build.
- **`ai/canada_style/contracts/control_values.json`:** added `matches`, `teams` and `canada_matches`, copied from the stage 1 spec. The 1b spec now says the stage 1 `full_data` tests read them from there.
  - Why: the stage 1 spec says tests read expected numbers from this file, but these were missing, so the builder had typed them into the SQL. No existing value changed, and the contract version stays 1.0.0.

## 2027-01-01, before stage 3

- **`docs/specs/canada-03-visuals.md`:** the builder writes `block_shapes.json` once its own two shape checks pass. The checker then confirms the reading on a different match's page. If it disagrees, the stage fails and the file is removed.
  - Why: the spec made the file wait for the checker, but the checker only runs after the builder. The check is also no longer described as blind, because the spec and contract already state the reading.

## 2027-01-02, before stage 4b

- **`docs/specs/canada-04b-width-and-press.md`:** new spec for optimal width and how Canada presses.
  - Why: Tyler asked for both after the holdout run. Optimal width is one of Canada Soccer's principles, and the page only said how much Canada presses.
- **`ai/canada_style/contracts/canada.schema.json`:** added `style_detail`. Nothing existing changed, so the contract version stays 1.0.0.
- **`ai/canada_style/contracts/control_values.json`:** added `style_detail`, from a first pass that nobody else has checked yet. No existing value changed.
- **`docs/specs/canada-00-run.md`:** added stage 4b, based on stage 4.
- **`docs/specs/canada-05-page.md`:** "Press" also shows how Canada presses, and "Stay compact" also shows optimal width. The site copies seven data files. Both are agreed differences from the mockup, and the page keeps its nine sections.

## 2027-01-02, before stage 4c

- **`docs/specs/canada-04c-proofs.md`:** new spec for the proof behind every claim on the page.
  - Why: Tyler wants anyone to be able to check each claim. The analysis shows claims without proofs, and the last section lists each claim with its proof beside it.
- **`ai/canada_style/contracts/canada.schema.json`:** added `proofs`. Nothing existing changed, so the contract version stays 1.0.0.
- **`docs/specs/canada-00-run.md`:** added stage 4c, based on stage 4b.
- **`docs/specs/canada-05-page.md`:** added the last section, so the page has ten, and the site copies eight data files. Ask the Match no longer shows receipts under its answers; they are in the last section.
