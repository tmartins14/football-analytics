"""extract_style — reads Canada's width with the ball, and how the women's teams pressed.

Two pages of FIFA's reports are read: "In Possession Line Height & Team Length"
in Canada's five men's reports and all 26 from Paris 2024, and "Defensive
Pressure" in the Paris 2024 reports. Two numbers also come from "Key Statistics".

The shape page prints three unlabelled numbers per phase. Two checks settle that
they are length, width and line height, from left to right:

1. By rule: the line height must rise from Build Up Low to Build Up Mid to Final Third.
2. By eye: one page was rendered and its numbers matched to the arrows.

The values go to data/style_detail/, not to the facts table: a new metric there
would change the saved answers of Ask the Match. A value that can't be read is
kept as an empty cell with a reject_reason.

Usage:
    python -m ai.canada_style.extract_style    # run `make canada` first
"""

import csv
import io
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from ai.canada_style import fifa_pdf
from ai.canada_style.build import PROJECT_DIR, Paths, start_run
from ai.canada_style.extract_shapes import canada_matches
from ai.canada_style.fetch import FetchError, elapsed_ms, fetch_file, write_atomic
from ai.canada_style.fetch_paris import REPORT_FILES, REPORTS_URL, TEAM_IDS, fetch_reports

STYLE_DIR = PROJECT_DIR / "data" / "style_detail"
WIDTH_PATH = STYLE_DIR / "width.csv"
PRESSING_PATH = STYLE_DIR / "pressing_paris.csv"
UNREADABLE = "unreadable_in_pdf"

# The by-eye check, done on 2027-01-02 with 2026-M073-RSA-CAN, pages 6 and 7. On Canada's
# Build Up Low pitch the arrow to the left of the box is the length (38m), the arrow above
# it is the width (49m), and the arrow to its right runs from Canada's own goal line to the
# back of the box (21m). Set this to False if anyone finds the reading is wrong: the next
# export then removes style_detail.json.
EYE_CHECK_PASSED = True

# Metric ID to label and unit on the Defensive Pressure page. The men's rows use the same IDs.
PRESSURE_STATS = {
    "pressure.pressing_direction_inside": ("Pressing Direction Inside", ""),
    "pressure.pressing_direction_outside": ("Pressing Direction Outside", ""),
    "pressure.avg_pressure_duration_s": ("Avg Pressure Duration", "s"),
    "pressure.ball_recovery_time_s": ("Ball Recovery Time", "s"),
}
KEY_STATS = {
    "key.completed_line_breaks": "Completed Line Breaks",
    "key.receptions_in_the_final_third": "Receptions in the Final Third",
}


class StyleError(RuntimeError):
    """A report can't be tied to its teams."""


def read_width(
    match_id: str, source_url: str, teams: dict[str, str], pages: list[str], labels: fifa_pdf.ShapeLabels
) -> list[dict]:
    """Read both teams' shape with the ball from one report.

    Args:
        match_id: Match key.
        source_url: Link to the report.
        teams: Team name to team_id. It may hold more teams than the two playing.
        pages: Text of every page.
        labels: Labels from fifa_pdf.extract_shape_labels, read with PHASE_SHAPE_HEADER.

    Returns:
        Six rows of width.csv: three phases for each team.

    Raises:
        StyleError: The title can't be read, or names a team that is not in teams.
    """
    rows = []
    for name in _printed_teams(match_id, teams, pages):
        shape = fifa_pdf.read_phase_shape(pages, labels, name)
        for phase in fifa_pdf.SHAPE_PHASES:
            parts = {part: shape[phase, part] for part in fifa_pdf.SHAPE_PARTS}
            read = None not in parts.values()
            rows.append(
                {
                    "match_id": match_id,
                    "team_id": teams[name],
                    "phase": phase,
                    **{part: f"{reading.value:g}" if read else "" for part, reading in parts.items()},
                    "source_page": parts["width_m"].page if read else "",
                    "source_url": source_url,
                    "reject_reason": "" if read else UNREADABLE,
                }
            )
    return rows


def read_pressing(match_id: str, source_url: str, teams: dict[str, str], pages: list[str]) -> list[dict]:
    """Read both teams' pressing, line breaks and final-third receptions from one report.

    Args:
        match_id: Match key.
        source_url: Link to the report.
        teams: Team name to team_id. It may hold more teams than the two playing.
        pages: Text of every page.

    Returns:
        Twelve rows of pressing_paris.csv: six metrics for each team.

    Raises:
        StyleError: The title can't be read, or names a team that is not in teams.
    """
    printed = _printed_teams(match_id, teams, pages)
    readings = {
        (metric_id, unit or "count"): fifa_pdf.read_pressure_stat(pages, printed, label, unit)
        for metric_id, (label, unit) in PRESSURE_STATS.items()
    } | {(metric_id, "count"): fifa_pdf.read_key_stat(pages, printed, label) for metric_id, label in KEY_STATS.items()}
    return [
        {
            "match_id": match_id,
            "team_id": teams[name],
            "metric_id": metric_id,
            "value": f"{reading.value:g}" if reading else "",
            "unit": unit,
            "source_page": reading.page if reading else "",
            "source_url": source_url,
            "reject_reason": "" if reading else UNREADABLE,
        }
        for (metric_id, unit), by_team in readings.items()
        for name, reading in by_team.items()
    ]


def _printed_teams(match_id: str, teams: dict[str, str], pages: list[str]) -> tuple[str, str]:
    """Read the two team names, in the order used on every page."""
    info = fifa_pdf.read_match_info(pages)
    if info is None:
        raise StyleError(f"{match_id}: match details on page 1 or the key statistics page can't be read")
    if not set(info.teams) <= set(teams):
        raise StyleError(f"{match_id}: page 1 names {info.teams}, which the facts table does not expect")
    return info.teams


def find_rule_breaks(rows: list[dict]) -> list[str]:
    """Check that the line height rises from Build Up Low to Build Up Mid to Final Third.

    Args:
        rows: Rows of width.csv, for any number of matches and teams.

    Returns:
        One sentence for each team and match that breaks the rule or has a gap. Empty if the check passes.
    """
    heights: dict[tuple[str, str], dict[str, float]] = {}
    for row in rows:
        by_phase = heights.setdefault((row["match_id"], row["team_id"]), {})
        if row["line_height_m"]:
            by_phase[row["phase"]] = float(row["line_height_m"])
    return [
        f"{team_id} in {match_id}: {by_phase}"
        for (match_id, team_id), by_phase in heights.items()
        if set(by_phase) != set(fifa_pdf.SHAPE_PHASES)
        or not by_phase["build_up_low"] < by_phase["build_up_mid"] < by_phase["final_third"]
    ]


def load_rows(path: Path) -> list[dict]:
    """Read one of the two CSVs back.

    Args:
        path: WIDTH_PATH or PRESSING_PATH.

    Returns:
        Its rows, as text.
    """
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def _write_rows(path: Path, rows: list[dict]) -> None:
    """Write rows as CSV in one move."""
    text = io.StringIO()
    writer = csv.DictWriter(text, rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    write_atomic(path, text.getvalue().encode())


def _read_report(
    match_id: str, source_url: str, teams: dict[str, str], pdf_path: Path, pressing: bool
) -> tuple[list[dict], list[dict]]:
    """Read one PDF. Runs in a worker process."""
    pages = fifa_pdf.extract_pages(pdf_path)
    labels = fifa_pdf.extract_shape_labels(pdf_path, pages, fifa_pdf.PHASE_SHAPE_HEADER)
    width = read_width(match_id, source_url, teams, pages, labels)
    return width, read_pressing(match_id, source_url, teams, pages) if pressing else []


def main() -> int:
    """Read the 31 reports and write the two CSVs.

    Returns:
        Exit code: 0 on success, 1 on failure.
    """
    paths = Paths()
    if not paths.database.exists():
        print("FAILED: no facts table yet. Run `make canada` first.", file=sys.stderr)
        return 1
    log = start_run(paths)
    started = time.monotonic()
    statuses: Counter[str] = Counter()
    # Arguments of _read_report for each report.
    jobs = []
    try:
        for match_id, source_url, teams in canada_matches(paths.database):
            pdf_path = paths.raw_dir / "fifa_reports" / f"{match_id}.pdf"
            statuses[fetch_file(source_url, pdf_path)[1]] += 1
            jobs.append((match_id, source_url, teams, pdf_path, False))
        paris_dir = paths.raw_dir / "paris_2024"
        statuses.update(fetch_reports(paris_dir, log).values())
        for report_id, file_name in REPORT_FILES.items():
            jobs.append((report_id, f"{REPORTS_URL}/{file_name}", TEAM_IDS, paris_dir / file_name, True))
        print(f"Reports: {statuses['ok']} downloaded, {statuses['skipped']} already there", flush=True)
        with ProcessPoolExecutor() as pool:
            results = list(pool.map(_read_report, *zip(*jobs, strict=True)))
    except (FetchError, StyleError) as error:
        log.log("style_detail.read", "failed", duration_ms=elapsed_ms(started), reason=str(error))
        print(f"FAILED: {error}", file=sys.stderr)
        return 1

    for path, rows in (
        (WIDTH_PATH, [row for width, _ in results for row in width]),
        (PRESSING_PATH, [row for _, pressing in results for row in pressing]),
    ):
        rejected = [" ".join(list(row.values())[:3]) for row in rows if row["reject_reason"]]
        _write_rows(path, rows)
        log.log(
            f"style_detail.{path.stem}",
            "ok",
            rows_in=len(rows),
            rows_out=len(rows) - len(rejected),
            rows_rejected=len(rejected),
            duration_ms=elapsed_ms(started),
            reason=f"{UNREADABLE}: {', '.join(rejected)}" if rejected else None,
        )
        print(f"{len(rows)} rows, {len(rejected)} rejected -> {path}")
        for line in rejected:
            print(f"  {UNREADABLE}: {line}")

    breaks = find_rule_breaks(load_rows(WIDTH_PATH))
    print(f"Check by rule: {'FAILED, ' + '; '.join(breaks) if breaks else 'passed'}")
    print(f"Check by eye: {'passed' if EYE_CHECK_PASSED else 'FAILED'}")
    return 1 if breaks or not EYE_CHECK_PASSED else 0


if __name__ == "__main__":
    sys.exit(main())
