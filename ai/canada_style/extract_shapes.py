"""extract_shapes — reads Canada's men's shape pages and checks what each number means.

FIFA's "Defensive Line Height & Team Length" page prints three unlabelled numbers
per block. Two checks settle that they are width, length and line height:

1. By rule: the line height must fall from high to mid to low block.
2. By eye: one page was rendered and its numbers matched to the arrows.

The readings go to data/team_shapes/readings.csv with their page numbers. The
women's readings are already in the facts table.

Usage:
    python -m ai.canada_style.extract_shapes    # run `make canada` first
"""

import csv
import io
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from ai.canada_style import fifa_pdf
from ai.canada_style.build import PROJECT_DIR, Paths, query, start_run
from ai.canada_style.fetch import FetchError, elapsed_ms, fetch_file, write_atomic

READINGS_PATH = PROJECT_DIR / "data" / "team_shapes" / "readings.csv"
COLUMNS = ("match_id", "team_id", "block", *fifa_pdf.SHAPE_PARTS, "page", "source_url")

# The by-eye check, done on 2027-01-01 with 2026-M051-SUI-CAN, page 28 (Canada).
# The arrow above the box is the width (37m in the mid block), the arrow to its left is
# the length (25m), and the arrow to its right runs from Canada's own goal line to the
# back of the box (42m). Set this to False if anyone finds the reading is wrong: the
# next export then removes block_shapes.json and marks the compact row as pending.
EYE_CHECK_PASSED = True


class ShapeError(RuntimeError):
    """A report's shape page could not be read."""


@dataclass(frozen=True)
class ShapeReading:
    """One team's average shape in one block of one match, in metres."""

    match_id: str
    team_id: str
    block: str
    width_m: float
    length_m: float
    line_height_m: float
    page: int
    source_url: str


def read_report(
    match_id: str, source_url: str, teams: dict[str, str], pages: list[str], labels: fifa_pdf.ShapeLabels
) -> list[ShapeReading]:
    """Read both teams' shapes from one report.

    Args:
        match_id: Match key.
        source_url: Link to the report.
        teams: Team name to team_id for the two teams.
        pages: Text of every page.
        labels: Labels from fifa_pdf.extract_shape_labels.

    Returns:
        Six readings: three blocks for each team.

    Raises:
        ShapeError: A number is missing, or the team names differ from the facts table.
    """
    printed_teams = fifa_pdf.read_teams(pages)
    if printed_teams is None or set(printed_teams) != set(teams):
        raise ShapeError(f"{match_id}: the report names {printed_teams}, not {tuple(teams)}")
    readings = []
    for name, team_id in teams.items():
        shape = fifa_pdf.read_shape(pages, labels, name)
        for block in fifa_pdf.SHAPE_BLOCKS:
            parts = {part: shape[block, part] for part in fifa_pdf.SHAPE_PARTS}
            if None in parts.values():
                raise ShapeError(f"{match_id}: the {block} block for {name} could not be read")
            values = {part: reading.value for part, reading in parts.items()}
            page = parts["width_m"].page
            readings.append(ShapeReading(match_id, team_id, block, **values, page=page, source_url=source_url))
    return readings


def find_rule_breaks(readings: list[ShapeReading]) -> list[str]:
    """Check that the line height falls from high to mid to low block.

    Args:
        readings: Readings for any number of matches and teams.

    Returns:
        One sentence for each team and match that breaks the rule. Empty if the check passes.
    """
    heights: dict[tuple[str, str], dict[str, float]] = {}
    for reading in readings:
        heights.setdefault((reading.match_id, reading.team_id), {})[reading.block] = reading.line_height_m
    return [
        f"{team_id} in {match_id}: {blocks}"
        for (match_id, team_id), blocks in heights.items()
        if set(blocks) != set(fifa_pdf.SHAPE_BLOCKS) or not blocks["high"] > blocks["mid"] > blocks["low"]
    ]


def write_readings(readings: list[ShapeReading], path: Path) -> None:
    """Write the readings as a CSV.

    Args:
        readings: Readings to write.
        path: CSV to write.
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(COLUMNS)
    writer.writerows([getattr(reading, column) for column in COLUMNS] for reading in readings)
    write_atomic(path, buffer.getvalue().encode())


def load_readings(path: Path) -> list[ShapeReading]:
    """Read the CSV back.

    Args:
        path: CSV written by write_readings.

    Returns:
        The readings. Empty if the file does not exist.
    """
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as file:
        return [
            ShapeReading(
                **{
                    **row,
                    **{part: float(row[part]) for part in fifa_pdf.SHAPE_PARTS},
                    "page": int(row["page"]),
                }
            )
            for row in csv.DictReader(file)
        ]


def canada_matches(database: Path) -> list[tuple[str, str, dict[str, str]]]:
    """List Canada's men's matches.

    Args:
        database: DuckDB file built by dbt.

    Returns:
        Match ID, link to FIFA's report, and team name to team_id, for each match.
    """
    rows = query(
        database,
        """
        select match_id, source_url, home.team_name, home.team_id, away.team_name, away.team_id
        from dim_match
        inner join dim_team as home on home_team_id = home.team_id
        inner join dim_team as away on away_team_id = away.team_id
        where 'CAN' in (home_team_id, away_team_id)
        order by match_id
        """,
    )
    return [(match_id, url, {home: home_id, away: away_id}) for match_id, url, home, home_id, away, away_id in rows]


def main() -> int:
    """Read the reports for Canada's men's matches and write the CSV.

    Returns:
        Exit code: 0 on success, 1 on failure.
    """
    paths = Paths()
    if not paths.database.exists():
        print("FAILED: no facts table yet. Run `make canada` first.", file=sys.stderr)
        return 1
    log = start_run(paths)
    matches = canada_matches(paths.database)
    readings = []
    for match_id, source_url, teams in matches:
        started = time.monotonic()
        pdf_path = paths.raw_dir / "fifa_reports" / f"{match_id}.pdf"
        try:
            sha256, _ = fetch_file(source_url, pdf_path)
            pages = fifa_pdf.extract_pages(pdf_path)
            labels = fifa_pdf.extract_shape_labels(pdf_path, pages)
            found = read_report(match_id, source_url, teams, pages, labels)
        except (FetchError, ShapeError) as error:
            log.log(f"shapes.{match_id}", "failed", duration_ms=elapsed_ms(started), reason=str(error))
            print(f"FAILED: {error}", file=sys.stderr)
            return 1
        readings.extend(found)
        log.log(
            f"shapes.{match_id}", "ok", input_hash=sha256, rows_out=len(found), duration_ms=elapsed_ms(started)
        )

    write_readings(readings, READINGS_PATH)
    breaks = find_rule_breaks(readings)
    print(f"{len(readings)} readings from {len(matches)} reports -> {READINGS_PATH}")
    print(f"Check by rule: {'FAILED, ' + '; '.join(breaks) if breaks else 'passed'}")
    print(f"Check by eye: {'passed' if EYE_CHECK_PASSED else 'FAILED'}")
    return 1 if breaks or not EYE_CHECK_PASSED else 0


if __name__ == "__main__":
    sys.exit(main())
