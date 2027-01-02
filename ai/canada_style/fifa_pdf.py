"""fifa_pdf — reads numbers from FIFA's post-match summary report PDFs.

The reader functions take the text of every page and return one Reading per
team, keyed by the team name printed in the report. A value that is missing, or
that appears more than once, comes back as None. Nothing is guessed.

Team shape is the exception: the text does not say which number is which, so
read_shape works from where each number sits on the page.
"""

import logging
import re
from dataclasses import dataclass
from pathlib import Path

import pdfplumber

NUMBER = r"(\d+(?:\.\d+)?)"
KEY_STATS_HEADER = "Match Summary - Key Statistics"
SHAPE_HEADER = "Defensive Line Height & Team Length"
SHAPE_COLUMNS = "High Block / Press Mid Block Low Block"
SHAPE_BLOCKS = ("high", "mid", "low")
SHAPE_PARTS = ("width_m", "length_m", "line_height_m")
# The same page for a team with the ball, one pitch per phase.
PHASE_SHAPE_HEADER = "In Possession Line Height & Team Length"
PHASE_SHAPE_COLUMNS = "Build Up Low Build Up Mid Final Third Phase"
SHAPE_PHASES = ("build_up_low", "build_up_mid", "final_third")


@dataclass(frozen=True)
class Reading:
    """One number read from a report, and the page it is on (from 1)."""

    value: float
    page: int


Readings = dict[str, Reading | None]


@dataclass(frozen=True)
class MatchInfo:
    """What the title page says about a match. Teams and scores are in printed order."""

    teams: tuple[str, str]
    scores: tuple[int, int]
    stage: str
    match_number: int
    match_date: str
    venue: str
    kickoff: str


@dataclass(frozen=True)
class Label:
    """A distance printed on a shape page, such as 39m, and the middle of its text.

    x and y are fractions of the page's width and height, from the top left.
    """

    metres: int
    x: float
    y: float


ShapeLabels = dict[int, list[Label]]


def extract_pages(pdf_path: Path) -> list[str]:
    """Read the text of every page.

    Args:
        pdf_path: Report to read.

    Returns:
        One string per page, in order.
    """
    # The reports embed fonts with no bounding box; pdfminer warns once per page.
    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    pages = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            pages.append(page.extract_text() or "")
            page.close()
    return pages


def extract_shape_labels(pdf_path: Path, pages: list[str], header: str = SHAPE_HEADER) -> ShapeLabels:
    """Read the distances on a report's two shape pages, one per team, with their positions.

    Args:
        pdf_path: Report to read.
        pages: Text of every page, from extract_pages.
        header: SHAPE_HEADER for the pages without the ball, PHASE_SHAPE_HEADER for those with it.

    Returns:
        Labels by page number, for each page whose text has the shape heading.
    """
    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    numbers = [number for number, text in enumerate(pages, start=1) if f"\n{header} " in text]
    labels: ShapeLabels = {}
    with pdfplumber.open(pdf_path) as pdf:
        for number in numbers:
            page = pdf.pages[number - 1]
            labels[number] = [
                Label(
                    metres=int(word["text"][:-1]),
                    x=round((word["x0"] + word["x1"]) / 2 / page.width, 3),
                    y=round((word["top"] + word["bottom"]) / 2 / page.height, 3),
                )
                for word in page.extract_words()
                if re.fullmatch(r"\d+m", word["text"])
            ]
            page.close()
    return labels


def read_match_info(pages: list[str]) -> MatchInfo | None:
    """Read teams, score, stage, date, venue and kick-off.

    Teams, score and stage come from the title page. Date, venue and kick-off
    come from the line at the top of the key statistics page.

    Args:
        pages: Text of every page.

    Returns:
        The match details, or None if any of them can't be read.
    """
    title = re.search(r"^(.+) (\d+) - (\d+) (.+)\n(.+) - Match (\d+)$", pages[0], re.MULTILINE) if pages else None
    details = _find_once(pages, KEY_STATS_HEADER, r"\A(\d+ \w+ \d{4}) - (.+) - (\d\d:\d\d)$")
    if title is None or details is None:
        return None
    match_date, venue, kickoff = details[0].groups()
    return MatchInfo(
        teams=(title[1], title[4]),
        scores=(int(title[2]), int(title[3])),
        stage=title[5],
        match_number=int(title[6]),
        match_date=match_date,
        venue=venue,
        kickoff=kickoff,
    )


def read_teams(pages: list[str]) -> tuple[str, str] | None:
    """Read the two team names from the title, in the order used on every page.

    Args:
        pages: Text of every page.

    Returns:
        First and second team, or None if the title can't be read.
    """
    title = re.match(r"(.+?) \d+ - \d+ (.+)", pages[0]) if pages else None
    return (title[1], title[2]) if title else None


def _find_once(pages: list[str], header: str, pattern: str) -> tuple[re.Match, int] | None:
    """Find a line that appears once, on a page that also has the header line."""
    found = [
        (match, number)
        for number, page in enumerate(pages, start=1)
        if header in page.splitlines()
        for match in re.finditer(pattern, page, flags=re.MULTILINE)
    ]
    return found[0] if len(found) == 1 else None


def _read_pair(pages: list[str], teams: tuple[str, str], header: str, pattern: str) -> Readings:
    """Read a line holding one number for each team: group 1, then group 2."""
    found = _find_once(pages, header, pattern)
    if found is None:
        return dict.fromkeys(teams)
    match, page = found
    return {team: Reading(float(match[side]), page) for side, team in enumerate(teams, start=1)}


def read_possession(pages: list[str], teams: tuple[str, str]) -> Readings:
    """Read possession. The middle of the three numbers is the share neither team had.

    Args:
        pages: Text of every page.
        teams: Team names from read_teams.

    Returns:
        Possession in percent for each team.
    """
    return _read_pair(
        pages, teams, " ".join(teams), rf"^Total {NUMBER}% \d+(?:\.\d+)?% {NUMBER}% Total$"
    )


def read_phase(pages: list[str], teams: tuple[str, str], phase: str) -> Readings:
    """Read the share of time spent in one phase of play.

    Args:
        pages: Text of every page.
        teams: Team names from read_teams.
        phase: Phase as printed, such as "High Press".

    Returns:
        Share in percent for each team.
    """
    header = f"{teams[0]} Phases of Play {teams[1]}"
    return _read_pair(pages, teams, header, rf"^{NUMBER}% {re.escape(phase)} {NUMBER}%$")


def read_total_pressures(pages: list[str], teams: tuple[str, str]) -> Readings:
    """Read total pressures from the Defensive Pressure page.

    Args:
        pages: Text of every page.
        teams: Team names from read_teams.

    Returns:
        Total pressures for each team.
    """
    return _read_pair(pages, teams, "Defensive Pressure", r"^(\d+) Total Pressures (\d+)$")


def read_pressure_stat(pages: list[str], teams: tuple[str, str], label: str, unit: str = "") -> Readings:
    """Read another line of the Defensive Pressure page, such as Pressing Direction Inside.

    Letters of the sideways word DIRECTION can land at either end of these lines.

    Args:
        pages: Text of every page.
        teams: Team names in printed order.
        label: Statistic as printed.
        unit: Unit printed after each number, such as "s".

    Returns:
        The number for each team.
    """
    line = rf"^(?:[A-Z] )?{NUMBER}{unit} {re.escape(label)} {NUMBER}{unit}(?: [A-Z])?$"
    return _read_pair(pages, teams, "Defensive Pressure", line)


def read_key_stat(pages: list[str], teams: tuple[str, str], label: str) -> Readings:
    """Read a whole-number line of the Key Statistics page, such as Crosses.

    Args:
        pages: Text of every page.
        teams: Team names in printed order.
        label: Statistic as printed.

    Returns:
        The number for each team.
    """
    return _read_pair(pages, teams, KEY_STATS_HEADER, rf"^(\d+) {re.escape(label)} (\d+)$")


def read_key_stat_pressures(pages: list[str], teams: tuple[str, str]) -> tuple[Readings, Readings]:
    """Read "Defensive Pressures Applied", which prints the total, then direct in brackets.

    Args:
        pages: Text of every page.
        teams: Team names in printed order.

    Returns:
        Total pressures for each team, then direct pressures for each team.
    """
    label = r"Defensive Pressures Applied \(Direct Pressures\)"
    total = rf"^(\d+) \(\d+\) {label} (\d+) \(\d+\)$"
    direct = rf"^\d+ \((\d+)\) {label} \d+ \((\d+)\)$"
    return (
        _read_pair(pages, teams, KEY_STATS_HEADER, total),
        _read_pair(pages, teams, KEY_STATS_HEADER, direct),
    )


def _read_pitches(
    pages: list[str], labels: ShapeLabels, header: str, columns: str, names: tuple[str, ...]
) -> dict[tuple[str, str], Reading | None]:
    """Read width, length and line height from a page with one pitch per name, side by side.

    On each pitch the width is printed above the team, the length to its left
    and the line height to its right. A pitch that doesn't have exactly those
    three labels is not read.
    """
    readings: dict[tuple[str, str], Reading | None] = {(name, part): None for name in names for part in SHAPE_PARTS}
    found = _find_once(pages, header, rf"^{re.escape(columns)}$")
    if found is None:
        return readings
    page = found[1]
    for column, name in enumerate(names):
        on_pitch = sorted(
            (label for label in labels.get(page, []) if int(label.x * len(names)) == column),
            key=lambda label: label.x,
        )
        if len(on_pitch) != len(SHAPE_PARTS):
            continue
        length, width, line_height = on_pitch
        if width.y >= min(length.y, line_height.y):
            continue
        for part, label in zip(SHAPE_PARTS, (width, length, line_height), strict=True):
            readings[name, part] = Reading(float(label.metres), page)
    return readings


def read_shape(pages: list[str], labels: ShapeLabels, team: str) -> dict[tuple[str, str], Reading | None]:
    """Read a team's width, length and line height without the ball, for each block.

    Args:
        pages: Text of every page.
        labels: Labels from extract_shape_labels.
        team: Team name as printed.

    Returns:
        A Reading or None for each (block, part), such as ("high", "width_m").
    """
    return _read_pitches(pages, labels, f"{SHAPE_HEADER} {team}", SHAPE_COLUMNS, SHAPE_BLOCKS)


def read_phase_shape(pages: list[str], labels: ShapeLabels, team: str) -> dict[tuple[str, str], Reading | None]:
    """Read a team's width, length and line height with the ball, for each phase.

    Args:
        pages: Text of every page.
        labels: Labels from extract_shape_labels, read with PHASE_SHAPE_HEADER.
        team: Team name as printed.

    Returns:
        A Reading or None for each (phase, part), such as ("build_up_low", "width_m").
    """
    return _read_pitches(pages, labels, f"{PHASE_SHAPE_HEADER} {team}", PHASE_SHAPE_COLUMNS, SHAPE_PHASES)


def read_total_corners(pages: list[str], teams: tuple[str, str]) -> Readings:
    """Read total corners from each team's Set Plays page.

    The page prints corners and throw-ins as a pair of numbers above the labels
    "Total Corners Total Throw Ins", sometimes with a table row in between.

    Args:
        pages: Text of every page.
        teams: Team names from read_teams.

    Returns:
        Total corners for each team.
    """
    readings: Readings = {}
    for team in teams:
        found = _find_once(
            pages,
            f"Set Plays {team}",
            r"^Total Free Kicks Total Penalties\n((?:.+\n)+?)Total Corners Total Throw Ins$",
        )
        pairs = re.findall(r"^(\d+) \d+$", found[0][1], flags=re.MULTILINE) if found else []
        readings[team] = Reading(float(pairs[0]), found[1]) if found and len(pairs) == 1 else None
    return readings
