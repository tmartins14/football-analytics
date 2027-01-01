"""Runs the real dbt project on Canada's five matches, and tests the FIFA comparison."""

import csv
import json
import shutil
from pathlib import Path

import jsonschema
import pytest

from ai.canada_style import fifa_pdf
from ai.canada_style.build import (
    SCHEMA_PATH,
    BuildError,
    Paths,
    conflicts_from_check,
    query,
    start_run,
    transform,
)
from ai.canada_style.fetch import TABLES
from ai.canada_style.verify_fifa import check_match

FIXTURES = Path(__file__).parent / "fixtures"
FIXTURE_EXCLUDES = ("tag:release", "tag:full_data")
MATCHES, TEAMS = 5, 2
# Every build also loads the committed Paris 2024 CSVs: 26 matches, two teams each.
PARIS_PAIRS = 26 * 2


def _paths(folder: Path) -> Paths:
    raw_dir = folder / "raw"
    raw_dir.mkdir(parents=True)
    for table in TABLES:
        shutil.copy(FIXTURES / f"{table}.csv", raw_dir)
    return Paths(raw_dir, folder / "canada.duckdb", folder / "target", folder / "logs", folder / "output")


def _edit(path: Path, column: str, value: str, **where: str) -> None:
    """Change one cell in the single row that matches `where`."""
    with path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    [row] = [row for row in rows if all(row[key] == wanted for key, wanted in where.items())]
    row[column] = value
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _log_lines(log) -> list[dict]:
    return [json.loads(line) for line in log.path.read_text().splitlines()]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """One successful build on the fixtures: its paths, log and manifest."""
    paths = _paths(tmp_path_factory.mktemp("built"))
    log = start_run(paths)
    return paths, log, transform(paths, log, FIXTURE_EXCLUDES)


def test_manifest_follows_the_contract(built):
    """The written manifest is valid, and its counts come from the run."""
    paths, log, manifest = built
    definitions = json.loads(SCHEMA_PATH.read_text())["$defs"]
    written = json.loads((paths.output_dir / "run_manifest.json").read_text())
    jsonschema.validate(written, {"$ref": "#/$defs/run_manifest", "$defs": definitions})

    pairs = MATCHES * TEAMS
    assert written == manifest
    assert written["run_id"] == log.run_id
    assert written["rows_by_family"] == {
        "key": 13 * pairs + 4 * PARIS_PAIRS,
        "phase": 17 * pairs + 17 * PARIS_PAIRS,
        "pressure": 9 * pairs + 2 * PARIS_PAIRS,
        "set_play": 16 * pairs,
        "shape": 9 * PARIS_PAIRS,
    }
    assert written["rejected"] == [
        {"reason": "possession_in_contest", "rows": MATCHES},
        {"reason": "two_numbers_in_one_cell", "rows": 3 * pairs},
        {"reason": "unreadable_in_pdf", "rows": 1},  # the venue of 134624
    ]
    assert written["tests"]["passed"] > 0
    assert (written["tests"]["failed"], written["tests"]["skipped"]) == (0, 0)


def test_no_source_row_is_lost(built):
    """Rows in equal rows kept plus rows rejected."""
    [build] = [line for line in _log_lines(built[1]) if line["step"] == "dbt.build"]
    assert build["status"] == "ok"
    assert build["rows_in"] == build["rows_out"] + build["rows_rejected"]


def test_facts_hold_the_published_values(built):
    """One value from each family lands under the metric ID the later stages use."""
    rows = query(
        built[0].database,
        """
        select metric_id, value, unit, source_page from fct_team_match_metric
        where match_id = '2026-M051-SUI-CAN' and team_id = 'CAN' and metric_id in (
            'key.possession', 'phase.out_of_possession.counter_press',
            'pressure.forced_turnovers', 'set_play.summary.total_corners')
        order by metric_id
        """,
    )
    assert rows == [
        ("key.possession", 40.1, "%", None),
        ("phase.out_of_possession.counter_press", 11.0, "%", None),
        ("pressure.forced_turnovers", 50.0, "count", 29),
        ("set_play.summary.total_corners", 7.0, "count", 40),
    ]


def test_impossible_percentage_fails_the_build(tmp_path):
    """A 140% phase share fails, is named in the log, and keeps the last good manifest."""
    paths = _paths(tmp_path)
    manifest_path = paths.output_dir / "run_manifest.json"
    manifest_path.parent.mkdir()
    manifest_path.write_text("last good manifest")
    _edit(
        paths.raw_dir / "team_phases.csv", "value", "140.0",
        match_id="2026-M003-CAN-BIH", team_id="CAN", phase="High Press",
    )  # fmt: skip

    log = start_run(paths)
    with pytest.raises(BuildError, match="failed 1"):
        transform(paths, log, FIXTURE_EXCLUDES)

    failed = [line for line in _log_lines(log) if line["status"] == "failed"]
    assert [line["step"] for line in failed] == ["dbt.test.assert_percentages_between_0_and_100", "dbt.build"]
    assert manifest_path.read_text() == "last good manifest"


def test_failed_cast_is_counted_not_dropped(tmp_path):
    """Text that isn't a number goes to rejected_rows and fails the completeness test."""
    paths = _paths(tmp_path)
    _edit(
        paths.raw_dir / "team_phases.csv", "value", "n/a",
        match_id="2026-M003-CAN-BIH", team_id="CAN", phase="High Press",
    )  # fmt: skip

    log = start_run(paths)
    with pytest.raises(BuildError):
        transform(paths, log, FIXTURE_EXCLUDES)

    assert query(paths.database, "select metric_id, value_text from rejected_rows where reason = 'cast_failed'") == [
        ("phase.out_of_possession.high_press", "n/a")
    ]
    failed = {line["step"] for line in _log_lines(log) if line["status"] == "failed"}
    assert "dbt.test.assert_every_metric_for_both_teams" in failed


# --- FIFA comparison ---

NAMES = {"Switzerland": "SUI", "Canada": "CAN"}
FACTS = {
    ("2026-M051-SUI-CAN", team, metric): value
    for metric, values in {
        "key.possession": (48.8, 40.1),
        "phase.out_of_possession.high_press": (3.0, 10.0),
        "pressure.total_pressures": (216.0, 299.0),
        "set_play.summary.total_corners": (2.0, 7.0),
    }.items()
    for team, value in zip(("SUI", "CAN"), values, strict=True)
}


@pytest.fixture
def report():
    """Text of a report, one string per page, cut down to the lines that matter."""
    return (FIXTURES / "fifa_report.txt").read_text().split("=== page\n")


def _check(pages, facts=FACTS):
    return check_match("2026-M051-SUI-CAN", "https://example.test/report.pdf", NAMES, facts, pages)


def test_report_values_match_the_facts(report):
    """All four metrics are read for both teams, with the page each came from."""
    rows = _check(report)
    assert len(rows) == 8
    assert {row["result"] for row in rows} == {"match"}
    assert [row["page"] for row in rows] == [2, 2, 3, 3, 4, 4, 5, 6]


def test_different_value_is_a_mismatch_and_a_conflict(report):
    """A mismatch reaches the manifest with both values and both links."""
    facts = {**FACTS, ("2026-M051-SUI-CAN", "CAN", "pressure.total_pressures"): 300.0}
    [conflict] = conflicts_from_check({"rows": _check(report, facts)})
    assert (conflict["used"], conflict["other"]) == ("300.0", "299.0")
    assert conflict["used_url"].endswith("/team_defensive_pressure.csv")
    assert conflict["other_url"] == "https://example.test/report.pdf#page=4"


@pytest.mark.parametrize(
    ("page", "old", "new", "metric_id", "teams"),
    [
        (1, "Total 48.8%", "Total --", "key.possession", ["SUI", "CAN"]),
        (3, "216 Total Pressures 299", "216 Total Pressures 299\n9 Total Pressures 9", "pressure.total_pressures", ["SUI", "CAN"]),
        (5, "7 27\n", "", "set_play.summary.total_corners", ["CAN"]),
    ],
)  # fmt: skip
def test_missing_or_repeated_value_is_unreadable(report, page, old, new, metric_id, teams):
    """The reader never picks between candidates or assumes a match."""
    assert old in report[page]
    report[page] = report[page].replace(old, new)
    unreadable = [(row["metric_id"], row["team_id"]) for row in _check(report) if row["result"] == "unreadable"]
    assert unreadable == [(metric_id, team) for team in teams]


def test_unknown_team_names_make_everything_unreadable(report):
    """If the title names other teams, no number is assigned to anyone."""
    report[0] = report[0].replace("Switzerland", "Sweden")
    assert {row["result"] for row in _check(report)} == {"unreadable"}
    assert fifa_pdf.read_teams(report) == ("Sweden", "Canada")
