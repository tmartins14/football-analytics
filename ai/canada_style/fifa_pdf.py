"""fifa_pdf — reads numbers from FIFA's post-match summary report PDFs.

Each read_* function takes the text of every page and returns one Reading per
team, keyed by the team name printed in the report. A value that is missing, or
that appears more than once, comes back as None. Nothing is guessed.
"""

import logging
import re
from dataclasses import dataclass
from pathlib import Path

import pdfplumber

NUMBER = r"(\d+(?:\.\d+)?)"


@dataclass(frozen=True)
class Reading:
    """One number read from a report, and the page it is on (from 1)."""

    value: float
    page: int


Readings = dict[str, Reading | None]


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
