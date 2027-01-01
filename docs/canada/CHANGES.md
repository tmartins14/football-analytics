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
