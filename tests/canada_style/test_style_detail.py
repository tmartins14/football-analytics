"""Tests for width with the ball and how Canada presses.

fixtures/style_detail/ holds the text of the pages that are read, and the shape
labels with their positions, for three reports.
"""

import csv
import json
import re
from dataclasses import replace
from pathlib import Path

import pytest

from ai.canada_style import export_style, extract_style, fifa_pdf
from ai.canada_style.build import CONTROL_VALUES_PATH, PROJECT_DIR, Paths
from ai.canada_style.export_style import CONTROL_NAMES, LOWEST_FIRST, Measure
from ai.canada_style.export_visuals import (
    COUNTER_PRESS,
    EXCLUDED_MATCH,
    MEN,
    TEAM_SETS,
    WOMEN,
    ExportError,
    ordinal,
    validate,
)
from ai.canada_style.extract_style import StyleError
from ai.canada_style.fetch_paris import REPORT_IDS, TEAM_IDS

FIXTURES = Path(__file__).parent / "fixtures" / "style_detail"
CONTROL = json.loads(CONTROL_VALUES_PATH.read_text(encoding="utf-8"))["style_detail"]
WIDTH = extract_style.load_rows(extract_style.WIDTH_PATH)
PRESSING = extract_style.load_rows(extract_style.PRESSING_PATH)
EXPORTED = json.loads((PROJECT_DIR / "output" / export_style.STYLE_DETAIL_NAME).read_text(encoding="utf-8"))
MEN_TEAMS = {"Switzerland": "SUI", "Canada": "CAN"}


def _load_extract(name: str) -> tuple[list[str], fifa_pdf.ShapeLabels]:
    """Rebuild a report's pages and shape labels from its saved extract."""
    extract = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    pages = [""] * max(int(number) for number in extract["pages"])
    for number, lines in extract["pages"].items():
        pages[int(number) - 1] = "\n".join(lines)
    return pages, {int(number): [fifa_pdf.Label(*label) for label in found] for number, found in extract["labels"].items()}


# --- Reading the reports ---


def test_reads_width_with_the_ball():
    """Left to right on each pitch: length, width, line height. Checked against the page by eye."""
    rows = extract_style.read_width("m", "url", MEN_TEAMS, *_load_extract("2026-M051-SUI-CAN"))
    found = {
        (row["team_id"], row["phase"]): (row["width_m"], row["length_m"], row["line_height_m"], row["source_page"])
        for row in rows
    }
    assert found == {
        ("SUI", "build_up_low"): ("57", "37", "19", 6),
        ("SUI", "build_up_mid"): ("51", "32", "41", 6),
        ("SUI", "final_third"): ("42", "37", "54", 6),
        ("CAN", "build_up_low"): ("51", "39", "19", 7),
        ("CAN", "build_up_mid"): ("51", "31", "44", 7),
        ("CAN", "final_third"): ("41", "30", "61", 7),
    }


@pytest.mark.parametrize("report_id", ["134619", "134639"])
def test_committed_paris_rows_equal_the_saved_pages(report_id):
    """Reading the saved text gives the committed rows, pages included."""
    pages, labels = _load_extract(report_id)
    url = next(row["source_url"] for row in WIDTH if row["match_id"] == report_id)
    width = extract_style.read_width(report_id, url, TEAM_IDS, pages, labels)
    pressing = extract_style.read_pressing(report_id, url, TEAM_IDS, pages)
    for rows, committed in ((width, WIDTH), (pressing, PRESSING)):
        as_text = [{key: str(value) for key, value in row.items()} for row in rows]
        assert as_text == [row for row in committed if row["match_id"] == report_id]


def test_reads_pressing():
    """The stray letters of the sideways word DIRECTION don't matter."""
    rows = extract_style.read_pressing("134639", "url", TEAM_IDS, _load_extract("134639")[0])
    found = {(row["team_id"], row["metric_id"].split(".")[1]): (row["value"], row["source_page"]) for row in rows}
    assert found["CAN-W", "pressing_direction_inside"] == ("46", 30)
    assert found["GER-W", "pressing_direction_outside"] == ("134", 30)
    assert found["CAN-W", "avg_pressure_duration_s"] == ("1.86", 30)
    assert found["GER-W", "ball_recovery_time_s"] == ("8.94", 30)
    assert found["CAN-W", "completed_line_breaks"] == ("139", 3)
    assert found["GER-W", "receptions_in_the_final_third"] == ("137", 3)


def test_a_value_that_cannot_be_read_is_rejected_not_guessed():
    """One missing label empties the phase, and a line printed twice is not read."""
    pages, labels = _load_extract("2026-M051-SUI-CAN")
    labels[7] = labels[7][1:]
    pages[28] = pages[28].replace("54.", "54").replace("Avg Pressure Duration", "Avg Pressure Duration ?")
    width = extract_style.read_width("m", "url", MEN_TEAMS, pages, labels)
    assert [(row["team_id"], row["phase"]) for row in width if row["reject_reason"]] == [("CAN", "final_third")]
    assert all(not row["reject_reason"] or row["width_m"] == row["source_page"] == "" for row in width)
    pressing = extract_style.read_pressing("m", "url", MEN_TEAMS, pages)
    rejected = [row for row in pressing if row["reject_reason"]]
    assert {row["metric_id"] for row in rejected} == {"pressure.avg_pressure_duration_s"}
    assert {(row["value"], row["reject_reason"]) for row in rejected} == {("", extract_style.UNREADABLE)}


def test_an_unknown_team_stops_the_reading():
    """Numbers are never given to a team by guessing."""
    with pytest.raises(StyleError, match="Switzerland"):
        extract_style.read_width("m", "url", {"Canada": "CAN"}, *_load_extract("2026-M051-SUI-CAN"))


# --- The committed CSVs ---


def test_committed_rows_are_complete():
    """Three phases and six metrics for both teams of every report, each with its page."""
    men = {row["match_id"] for row in WIDTH} - set(REPORT_IDS)
    assert len(men) == 5
    assert len(WIDTH) == len({(row["match_id"], row["team_id"], row["phase"]) for row in WIDTH}) == (5 + 26) * 2 * 3
    assert len(PRESSING) == len({(row["match_id"], row["team_id"], row["metric_id"]) for row in PRESSING}) == 26 * 2 * 6
    assert {row["match_id"] for row in PRESSING} == set(REPORT_IDS)
    assert not any(row["reject_reason"] for row in WIDTH + PRESSING)
    assert all(int(row["source_page"]) > 0 and row["source_url"] for row in WIDTH + PRESSING)


def test_line_height_rises_in_every_report():
    """The check by rule passes, and catches two numbers in the wrong order."""
    assert extract_style.find_rule_breaks(WIDTH) == []
    swapped = [{**row, "line_height_m": row["length_m"], "length_m": row["line_height_m"]} for row in WIDTH[:3]]
    assert len(extract_style.find_rule_breaks(swapped + WIDTH[3:])) == 1


# --- The measures ---


def test_shares_are_pooled_and_rates_are_averaged():
    """A share adds up the counts first. A rate is worked out per match, then averaged."""
    match = {metric_id: 1.0 for metric_id in export_style.SOURCE_METRICS}
    first = match | {"key.possession": 50.0, "key.completed_line_breaks": 100.0}
    first |= {export_style.INSIDE: 10.0, export_style.OUTSIDE: 90.0}
    second = match | {"key.possession": 25.0, "key.completed_line_breaks": 100.0}
    second |= {export_style.INSIDE: 50.0, export_style.OUTSIDE: 50.0, export_style.DIRECT: 2.0, export_style.TOTAL: 9.0}
    found = export_style.measure_team([first, second])
    assert found[export_style.LINE_BREAKS_PER_50] == 150.0
    assert found[export_style.PRESSED_OUTSIDE] == 70.0
    assert found[export_style.DIRECT_SHARE] == 30.0


def _facts(missing: str | None = None) -> tuple[dict, dict]:
    """Give every team one equal match, with one women's metric left out if asked."""
    names = {item.key: {f"{item.key}{n}": "x" for n in range(item.size - 1)} | {item.canada: "x"} for item in TEAM_SETS}
    facts = {team: {"m": {m: 1.0 for m in export_style.SOURCE_METRICS}} for teams in names.values() for team in teams}
    if missing:
        del facts["women3"]["m"][missing]
    return facts, names


def test_a_metric_with_a_gap_is_not_ranked():
    """A complete table is ranked. One missing value of one other team stops the export."""
    assert export_style.rank_measures(*_facts())["women", export_style.DURATION].rank == 1
    with pytest.raises(ExportError, match="avg_pressure_duration_s was not read for women3"):
        export_style.rank_measures(*_facts(missing=export_style.DURATION))


def test_ranks_and_thirds():
    """Ties share the better rank, and the shortest recovery time is 1st."""
    values = {"A": 9.0, "B": 7.0, "CAN": 7.0, "D": 1.0}
    assert Measure({}, values, "CAN").rank == 2
    assert Measure({}, values | {"D": 8.0}, "CAN", lowest_first=True).rank == 1
    for rank, third in ((16, "top"), (17, "middle"), (32, "middle"), (33, "bottom"), (48, "bottom")):
        others = {f"T{n}": 1.0 if n < rank - 1 else -1.0 for n in range(47)}
        assert Measure({}, {"CAN": 0.0, **others}, "CAN").third == third


@pytest.mark.parametrize(
    ("canada", "opponents", "words"),
    [
        (49.0, 50.0, "narrower"),
        (49.25, 50.0, "about the same"),
        (51.0, 50.0, "about the same"),
        (51.25, 50.0, "wider"),
    ],
)
def test_width_rule(canada, opponents, words):
    """1 m or more narrower is narrower, within 1 m is the same, and the rest is wider."""
    assert export_style.compare_width(canada, opponents) == words


def test_the_qatar_match_is_left_out():
    """It is in the CSV, but changes no average."""
    assert EXCLUDED_MATCH in {row["match_id"] for row in WIDTH}
    changed = [row | {"width_m": "1"} if row["match_id"] == EXCLUDED_MATCH else row for row in WIDTH]
    assert export_style.average_width(changed, MEN) == export_style.average_width(WIDTH, MEN)


# --- The committed output ---


def test_output_follows_the_contract():
    """The file is valid against the schema."""
    validate(EXPORTED, "style_detail")


@pytest.mark.parametrize("team_set", TEAM_SETS, ids=lambda item: item.key)
def test_output_holds_the_control_values(team_set):
    """Six widths and the three ranked rows equal the control values."""
    [width] = [item for item in EXPORTED["width"] if item["team_set"] == team_set.key]
    assert width["matches"] == 4
    for phase in width["phases"]:
        expected = CONTROL["width_m"][team_set.key][phase["phase"]]
        assert {"canada": phase["canada_m"], "opponents": phase["opponents_m"]} == expected
        assert phase["label"].endswith("with the ball")
    rows = [row for row in EXPORTED["rank_strips"] if row["team_set"] == team_set.key]
    assert [row["metric_id"] for row in rows] == [metric_id for metric_id, *_ in export_style.STRIP_ROWS]
    for row in rows:
        expected = CONTROL["measures"][team_set.key][CONTROL_NAMES[row["metric_id"]]]
        assert {"value": row["highlight"]["value"], "rank": row["highlight"]["rank"]} == expected
        assert len(row["teams"]) == row["highlight"]["of"] == CONTROL["measures"][team_set.key]["of"]


def _measures() -> dict:
    """Build measures that hold the control values, and a counter-press in the middle."""
    measures = {}
    for team_set in TEAM_SETS:
        wanted = {key: CONTROL["measures"][team_set.key][name].values() for key, name in CONTROL_NAMES.items()}
        for metric_id, (value, rank) in (wanted | {COUNTER_PRESS: (12.5, team_set.size // 2)}).items():
            lowest_first = metric_id in LOWEST_FIRST
            better = value - 1 if lowest_first else value + 1
            worse = value + 1 if lowest_first else value - 1
            others = {f"T{n}": better if n < rank - 1 else worse for n in range(team_set.size - 1)}
            values = {team_set.canada: value, **others}
            measures[team_set.key, metric_id] = Measure({}, values, team_set.canada, lowest_first)
    return measures


def test_a_number_that_differs_from_the_control_values_stops_the_export():
    """The committed widths and the right measures pass. One changed rank or width does not."""
    widths = {item.key: export_style.average_width(WIDTH, item) for item in TEAM_SETS}
    measures = _measures()
    export_style.check_control(widths, measures, CONTROL)
    duration = measures["men", export_style.DURATION]
    changed = measures | {("men", export_style.DURATION): replace(duration, values=duration.values | {"T0": 0.0})}
    with pytest.raises(ExportError, match="men pressure_duration_s"):
        export_style.check_control(widths, changed, CONTROL)
    widths["women"]["phases"][0]["canada_m"] += 0.25
    with pytest.raises(ExportError, match="women build_up_low"):
        export_style.check_control(widths, measures, CONTROL)


def test_sentences():
    """Three per team, with the control values in them and the matches they cover."""
    sentences = {(test["team_set"], test["test"]): test["sentence"] for test in EXPORTED["tests"]}
    assert len(EXPORTED["tests"]) == len(sentences) == 6
    assert sentences["men", "narrow"] == (
        "At the 2026 World Cup, without the Qatar match, Canada's men with the ball were narrower than their "
        "opponents in low build-up (50 m against 54.75 m), about the same width in mid build-up (51.25 m against "
        "51.75 m) and narrower in the final third (39.75 m against 41.25 m)."
    )
    assert "wider in the final third (41.25 m against 39.5 m)" in sentences["women", "narrow"]
    assert "101.43 completed line breaks a match (26th of 48, in the middle third)" in sentences["men", "enough"]
    assert "10.62 seconds on average" in sentences["women", "payoff"]
    for (team_set, _), sentence in sentences.items():
        assert ("without the Qatar match" in sentence) == (team_set == MEN.key)
        assert ("At Paris 2024" in sentence) == (team_set == WOMEN.key)


@pytest.mark.parametrize("team_set", TEAM_SETS, ids=lambda item: item.key)
def test_sentences_hold_the_control_values(team_set):
    """Every width, value, rank and third in the committed sentences, each in its place.

    The counter-press has no control value, so it is compared with rank_strips.json.
    """
    sentences = {test["test"]: test["sentence"] for test in EXPORTED["tests"] if test["team_set"] == team_set.key}
    measures = CONTROL["measures"][team_set.key]
    strips = json.loads((PROJECT_DIR / "output" / "rank_strips.json").read_text(encoding="utf-8"))["rows"]
    [counter_press] = [
        row["highlight"] for row in strips if (row["team_set"], row["metric_id"]) == (team_set.key, COUNTER_PRESS)
    ]

    def place(rank: int) -> str:
        third = "top" if rank <= team_set.size / 3 else "middle" if rank <= team_set.size * 2 / 3 else "bottom"
        return f"{ordinal(rank)} of {team_set.size}, in the {third} third"

    widths = CONTROL["width_m"][team_set.key].values()
    assert re.findall(r"\(.*?\)", sentences["narrow"]) == [
        f"({width['canada']:g} m against {width['opponents']:g} m)" for width in widths
    ]
    line_breaks, receptions = measures["line_breaks_per_50"], measures["final_third_receptions_per_50"]
    assert sentences["enough"].endswith(
        f", adjusted to 50% possession, averaged {line_breaks['value']:g} completed line breaks a match "
        f"({place(line_breaks['rank'])}) and {receptions['value']:g} receptions in the final third "
        f"({place(receptions['rank'])})."
    )
    recovery = measures["ball_recovery_time_s"]
    assert sentences["payoff"].endswith(
        f" took {recovery['value']:g} seconds on average to win the ball back ({place(recovery['rank'])}, where 1st "
        f"is the shortest), and spent {counter_press['value']:g}% of their time without the ball in a counter-press "
        f"({place(counter_press['rank'])})."
    )


def test_nothing_calls_a_width_optimal_and_only_heiner_moller_is_credited():
    """None of the coaches gave a width in metres, and Marsch and Stoney did not define the principle."""
    text = json.dumps(EXPORTED, ensure_ascii=False)
    assert "optimal" not in text.lower()
    assert "Heiner-Møller" in EXPORTED["definition"]["note"]
    assert "ours, not Canada Soccer's" in EXPORTED["definition"]["note"]
    assert "Marsch" not in text


def test_a_failed_eye_check_removes_the_file(tmp_path, monkeypatch):
    """An older file must not stay behind."""
    (tmp_path / export_style.STYLE_DETAIL_NAME).write_text("{}")
    monkeypatch.setattr(extract_style, "EYE_CHECK_PASSED", False)
    with pytest.raises(ExportError, match="check by eye failed"):
        export_style.export(replace(Paths(), output_dir=tmp_path), "run")
    assert not (tmp_path / export_style.STYLE_DETAIL_NAME).exists()


def test_the_facts_table_gains_no_metric():
    """The saved answers of Ask the Match depend on its list of metrics."""
    with (PROJECT_DIR / "transform" / "seeds" / "metric_definitions.csv").open(newline="", encoding="utf-8") as file:
        known = {row["metric_id"] for row in csv.DictReader(file)}
    used = {metric_id for item in EXPORTED["tests"] + EXPORTED["rank_strips"] for metric_id in item.get("metric_ids", [])}
    used |= {row["metric_id"] for row in EXPORTED["rank_strips"]}
    new = {metric_id for metric_id in used if metric_id.startswith(("derived.", "shape_in_possession."))}
    assert len(new) == 7
    assert not new & known
    assert used - new <= known
