"""Tests for the Paris 2024 reports: reading, the committed CSVs, and the dbt rules for gaps.

fixtures/paris_2024/ holds the text of the pages that are read, and the shape
labels with their positions, for Canada's four matches and one other.
"""

import csv
import json
import shutil
from collections import defaultdict
from pathlib import Path

import pytest

from ai.canada_style import fetch_paris, fifa_pdf
from ai.canada_style.build import CONTROL_VALUES_PATH, BuildError, Paths, query, start_run, transform
from ai.canada_style.fetch import TABLES
from ai.canada_style.fetch_paris import REPORT_FILES, TEAM_IDS, ReportError, fetch_reports, parse_report, rank_canada
from ai.canada_style.run_log import RunLog

FIXTURES = Path(__file__).parent / "fixtures"
COMMITTED = Paths().paris_dir
CONTROL = json.loads(CONTROL_VALUES_PATH.read_text())["paris_2024"]
FIXTURE_EXCLUDES = ("tag:release", "tag:full_data")


def _load_extract(report_id: str) -> tuple[list[str], fifa_pdf.ShapeLabels]:
    """Rebuild a report's pages and shape labels from its saved extract."""
    extract = json.loads((FIXTURES / "paris_2024" / f"{report_id}.json").read_text(encoding="utf-8"))
    pages = [""] * max(int(number) for number in extract["pages"])
    for number, lines in extract["pages"].items():
        pages[int(number) - 1] = "\n".join(lines)
    labels = {int(number): [fifa_pdf.Label(*label) for label in found] for number, found in extract["labels"].items()}
    return pages, labels


def _values_by_team(rows: list[dict]) -> dict[str, dict[str, float | None]]:
    """Index metric rows as team, then metric. Unread values are None."""
    values = defaultdict(dict)
    for row in rows:
        values[row["team_id"]][row["metric_id"]] = float(row["value"]) if row["value"] else None
    return values


def _read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


# --- Reading the reports ---


@pytest.mark.parametrize("report_id", CONTROL["matches"])
def test_canada_matches_equal_the_control_values(report_id):
    """Both teams' goals, phases, pressures, turnovers and shapes are read correctly."""
    _, rows = parse_report(report_id, *_load_extract(report_id))
    expected = {}
    for team_id, numbers in CONTROL["matches"][report_id].items():
        expected[team_id] = {
            "key.goals": numbers["goals"],
            "key.forced_turnovers": numbers["forced_turnovers"],
            "pressure.total_pressures": numbers["total_pressures"],
            "pressure.direct_pressures": numbers["direct_pressures"],
        }
        for group in ("in_possession", "out_of_possession"):
            expected[team_id] |= {f"phase.{group}.{phase}": value for phase, value in numbers[group].items()}
        for block, shape in numbers["shape"].items():
            for part, value in zip(fifa_pdf.SHAPE_PARTS, shape, strict=True):
                expected[team_id][f"shape.{block}.{part}"] = value

    found = _values_by_team(rows)
    assert found.keys() == expected.keys()
    for team_id, metrics in expected.items():
        assert len(metrics) == 30
        assert {metric: found[team_id][metric] for metric in metrics} == metrics


def test_match_row_and_page_numbers():
    """The match row follows the title page, and each value carries its page."""
    match, rows = parse_report("134639", *_load_extract("134639"))
    assert match == {
        "match_id": "134639",
        "match_number": 22,
        "date": "03 August 2024",
        "kickoff": "19:00",
        "stage": "Quarter-final",
        "venue": "Stade de Marseille",
        "home_team_id": "CAN-W",
        "away_team_id": "GER-W",
        "home_score": 0,
        "away_score": 0,
        "source_url": f"{fetch_paris.REPORTS_URL}/report_134639.pdf",
    }
    pages = {(row["team_id"], row["metric_id"]): row["source_page"] for row in rows}
    assert pages["CAN-W", "key.crosses"] == 3
    assert pages["CAN-W", "phase.out_of_possession.high_press"] == 4
    assert pages["CAN-W", "shape.low.width_m"] == 28
    assert pages["GER-W", "shape.low.width_m"] == 29


def test_middle_possession_number_belongs_to_neither_team():
    """55.2, 11.1 and 33.6 are Canada, in contest, New Zealand."""
    _, rows = parse_report("134619", *_load_extract("134619"))
    values = _values_by_team(rows)
    assert (values["CAN-W"]["key.possession"], values["NZL-W"]["key.possession"]) == (55.2, 33.6)


@pytest.mark.parametrize(
    ("page", "old", "new", "unread"),
    [
        (4, "6% High Press 0%", "High Press", {"phase.out_of_possession.high_press"}),
        (3, "31 Crosses 7", "31 Crosses 7\n9 Crosses 9", {"key.crosses"}),
        (3, "178 (53) Defensive", "178 Defensive", {"pressure.total_pressures", "pressure.direct_pressures"}),
    ],
)
def test_missing_or_repeated_number_is_left_empty(page, old, new, unread):
    """A number that can't be read is empty for both teams, and nothing else changes."""
    pages, labels = _load_extract("134619")
    assert old in pages[page - 1]
    pages[page - 1] = pages[page - 1].replace(old, new)
    _, rows = parse_report("134619", pages, labels)
    empty = [(row["team_id"], row["metric_id"]) for row in rows if row["value"] == ""]
    assert sorted(empty) == sorted((team, metric) for team in ("CAN-W", "NZL-W") for metric in unread)
    assert all(row["source_page"] == "" for row in rows if row["value"] == "")


def test_unclear_shape_labels_are_left_empty():
    """A missing label, or a width that isn't above the team, empties that block only."""
    pages, labels = _load_extract("134619")
    high, mid = (
        sorted((label for label in labels[28] if int(label.x * 3) == column), key=lambda label: label.x)
        for column in (0, 1)
    )
    labels[28].remove(high[0])
    labels[28].remove(mid[1])
    labels[28].append(fifa_pdf.Label(mid[1].metres, mid[1].x, 0.95))

    _, rows = parse_report("134619", pages, labels)
    empty = {(row["team_id"], row["metric_id"]) for row in rows if row["value"] == ""}
    assert empty == {("CAN-W", f"shape.{block}.{part}") for block in ("high", "mid") for part in fifa_pdf.SHAPE_PARTS}


@pytest.mark.parametrize(("old", "new"), [("Canada 2 - 1", "Canada"), ("New Zealand", "Old Zealand")])
def test_unreadable_title_stops_the_report(old, new):
    """Without two known teams, no number is given to anyone."""
    pages, labels = _load_extract("134619")
    pages[0] = pages[0].replace(old, new)
    with pytest.raises(ReportError, match="report 134619"):
        parse_report("134619", pages, labels)


def test_reports_are_downloaded_once(tmp_path):
    """All 26 files are fetched under FIFA's names, and a second run needs no source."""
    remote = tmp_path / "remote"
    remote.mkdir()
    for name in REPORT_FILES.values():
        (remote / name).write_text(name)
    log = RunLog(tmp_path / "logs", "run-1", "abc")

    first = fetch_reports(tmp_path / "reports", log, remote.as_uri())
    shutil.rmtree(remote)
    second = fetch_reports(tmp_path / "reports", log, remote.as_uri())
    assert (len(first), set(first.values()), set(second.values())) == (26, {"ok"}, {"skipped"})
    assert REPORT_FILES["134618"] == "report_134618-1.pdf"
    record = json.loads((tmp_path / "reports" / "_sources.json").read_text())
    assert all(len(entry["sha256"]) == 64 for entry in record.values())


# --- The committed CSVs ---


def test_committed_csvs_cover_the_tournament():
    """26 matches and 12 teams, with 52 rows for every metric that has no gap."""
    matches, teams = _read_csv(COMMITTED / "matches.csv"), _read_csv(COMMITTED / "teams.csv")
    assert [match["match_id"] for match in matches] == list(REPORT_FILES)
    assert {team["team_id"] for team in teams} == set(TEAM_IDS.values())
    assert len(teams) == 12

    by_metric = defaultdict(list)
    for row in _read_csv(COMMITTED / "team_metrics.csv"):
        by_metric[row["metric_id"]].append(row)
    assert len(by_metric) == 32
    for rows in by_metric.values():
        assert len({(row["match_id"], row["team_id"]) for row in rows}) == len(rows) == 52
        assert all(row["value"] and row["source_page"] for row in rows)


def test_committed_csvs_match_the_extracts():
    """The committed rows are what the reader returns today."""
    committed = _read_csv(COMMITTED / "team_metrics.csv")
    for path in (FIXTURES / "paris_2024").glob("*.json"):
        _, rows = parse_report(path.stem, *_load_extract(path.stem))
        as_text = [{key: str(value) for key, value in row.items()} for row in rows]
        assert [row for row in committed if row["match_id"] == path.stem] == as_text


# --- The dbt rules ---


def _paths(folder: Path) -> Paths:
    """Canada's five World Cup matches, and a copy of the committed Paris CSVs."""
    paths = Paths(
        folder / "raw", folder / "canada.duckdb", folder / "target", folder / "logs", folder / "output", folder / "paris"
    )
    paths.raw_dir.mkdir()
    for table in TABLES:
        shutil.copy(FIXTURES / f"{table}.csv", paths.raw_dir)
    shutil.copytree(COMMITTED, paths.paris_dir)
    return paths


def _replace_line(path: Path, start: str, new: str) -> None:
    """Replace the one line that begins with `start`. An empty `new` drops it."""
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    [index] = [index for index, line in enumerate(lines) if line.startswith(start)]
    lines[index] = new
    path.write_text("".join(lines), encoding="utf-8")


HIGH_PRESS = "phase.out_of_possession.high_press"


def test_recorded_gap_passes_and_is_not_ranked(tmp_path):
    """An unreadable value is rejected with its reason, and its metric loses its rank."""
    paths = _paths(tmp_path)
    line = f"134618,FRA-W,{HIGH_PRESS},"
    _replace_line(paths.paris_dir / "team_metrics.csv", line, f"{line},%,\n")
    manifest = transform(paths, start_run(paths), FIXTURE_EXCLUDES)

    assert manifest["tests"]["failed"] == 0
    assert query(
        paths.database, "select match_id, team_id, metric_id, reason from rejected_rows where team_id = 'FRA-W'"
    ) == [("134618", "FRA-W", HIGH_PRESS, "unreadable_in_pdf")]
    ranked = {metric_id: rest for metric_id, *rest in rank_canada(paths.database)}
    assert len(ranked) == 31
    assert HIGH_PRESS not in ranked
    for name, value in CONTROL["canada_averages"].items():
        [metric_id] = [metric for metric in (*ranked, HIGH_PRESS) if metric.split(".")[-1] == name]
        if metric_id != HIGH_PRESS:
            assert (ranked[metric_id][0], ranked[metric_id][2]) == (value, 12)


@pytest.mark.parametrize(
    ("file_name", "start", "new", "failed_test"),
    [
        ("team_metrics.csv", f"134618,FRA-W,{HIGH_PRESS},", "", "assert_every_metric_for_both_teams"),
        ("team_metrics.csv", "134619,CAN-W,key.goals,", "134619,CAN-W,key.goals,3,count,3\n", "assert_goals_match_scores"),
        (
            "team_metrics.csv",
            "134619,CAN-W,shape.low.line_height_m,",
            "134619,CAN-W,shape.low.line_height_m,60,m,28\n",
            "assert_line_height_falls_by_block",
        ),
    ],
)  # fmt: skip
def test_bad_paris_data_fails_the_build(tmp_path, file_name, start, new, failed_test):
    """A silent gap, a wrong score and a wrong shape order each stop the build."""
    paths = _paths(tmp_path)
    _replace_line(paths.paris_dir / file_name, start, new)
    log = start_run(paths)
    with pytest.raises(BuildError):
        transform(paths, log, FIXTURE_EXCLUDES)
    steps = [json.loads(line) for line in log.path.read_text().splitlines()]
    failed = [step["step"] for step in steps if step["status"] == "failed"]
    assert failed == [f"dbt.test.{failed_test}", "dbt.build"]
