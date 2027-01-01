"""Tests for the scorecard, the rank strips and the team shapes."""

import json
from dataclasses import replace

import duckdb
import pytest

from ai.canada_style import export_visuals as visuals
from ai.canada_style import extract_shapes
from ai.canada_style.build import CONTROL_VALUES_PATH, PROJECT_DIR, Paths
from ai.canada_style.export_visuals import (
    COUNTER_PRESS,
    GOALS,
    HIGH_PRESS,
    MEN,
    PRESSURES,
    STRIP_ROWS,
    TRANSITION,
    WOMEN,
    ExportError,
    Ranking,
)
from ai.canada_style.extract_shapes import ShapeError, ShapeReading
from ai.canada_style.fifa_pdf import SHAPE_BLOCKS, SHAPE_HEADER, SHAPE_COLUMNS, SHAPE_PARTS, Label

CONTROL = json.loads(CONTROL_VALUES_PATH.read_text(encoding="utf-8"))
OUTPUT = PROJECT_DIR / "output"
EXPORTED = {name: json.loads((OUTPUT / name).read_text(encoding="utf-8")) for name in ("scorecard.json", "rank_strips.json")}


# --- Committed outputs ---


@pytest.mark.parametrize("name", ["scorecard", "rank_strips", "block_shapes"])
def test_committed_outputs_follow_the_contract(name):
    """block_shapes.json may be missing, because it is removed when a shape check fails."""
    path = OUTPUT / f"{name}.json"
    if name == "block_shapes" and not path.exists():
        pytest.skip("block_shapes.json was left out")
    visuals.validate(json.loads(path.read_text(encoding="utf-8")), name)


def test_rank_strips_hold_the_control_values():
    """Canada's five men's ranks and five women's averages are the known-good ones."""
    rows = {(row["team_set"], row["metric_id"]): row for row in EXPORTED["rank_strips.json"]["rows"]}
    assert len(rows) == 2 * len(STRIP_ROWS)
    expected = {row["metric_id"]: row for row in CONTROL["ranks"]}
    averages = CONTROL["paris_2024"]["canada_averages"]
    for metric_id, *_ in STRIP_ROWS:
        men, women = rows["men", metric_id], rows["women", metric_id]
        assert (men["highlight"]["value"], men["highlight"]["rank"]) == (
            expected[metric_id]["value"],
            expected[metric_id]["rank"],
        )
        assert women["highlight"]["value"] == averages[metric_id.rsplit(".", 1)[-1]]
        assert (len(men["teams"]), len(women["teams"])) == (48, 12)
        assert (men["matches"], women["matches"]) == (4, 4)


def test_mens_scorecard_text():
    """The men's headlines and evidence are the ones in the spec."""
    rows = {row["principle"]: row["men"] for row in EXPORTED["scorecard.json"]["rows"]}
    assert rows["press"]["headline"] == "Yes, through timing rather than volume"
    assert rows["press"]["evidence"] == (
        "5th of 48 for time in a high press, 23rd for pressures, adjusted for possession"
    )
    assert rows["attack_quickly"]["headline"] == "Half: the breaks came, the goals didn't"
    assert rows["attack_quickly"]["evidence"] == "8th for time in attacking transition, 34th for goals"


def test_component_sample_is_the_exported_goal():
    """The goal that the momentMap tests draw is the real one."""
    sample = PROJECT_DIR.parents[1] / "libs/footballd3/sample_data/canada_goal_3857281_davies.json"
    goal = json.loads(sample.read_text(encoding="utf-8"))
    visuals.validate(goal, "goal")
    assert goal in json.loads((OUTPUT / "moments.json").read_text(encoding="utf-8"))["goals"]


# --- Ranks ---


def test_ordinals():
    """The teens all end in th."""
    numbers = (1, 2, 3, 4, 11, 12, 13, 21, 22, 23, 34)
    assert [visuals.ordinal(number) for number in numbers] == [
        "1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "23rd", "34th",
    ]  # fmt: skip


def test_ties_share_the_better_rank():
    """Two teams level behind the leader are both second."""
    values = {"A": 9.0, "B": 7.0, "CAN": 7.0, "D": 1.0}
    assert Ranking(names={}, values=values, canada="CAN", matches=4).rank == 2


def _write_facts(path, men=48):
    """Build a small facts table: every team plays once, plus Canada against Qatar."""
    teams = [("CAN", "men"), ("QAT", "men"), *((f"M{n}", "men") for n in range(men - 2))]
    teams += [("CAN-W", "women"), *((f"W{n}", "women") for n in range(11))]
    facts = []

    def play(match_id, home, away, high_press, pressures, possession):
        for team_id, index in ((home, 0), (away, 1)):
            values = {metric_id: 1.0 for metric_id, *_ in STRIP_ROWS} | {
                HIGH_PRESS: high_press[index],
                "pressure.total_pressures": pressures[index],
                "key.possession": possession[index],
            }
            facts.extend((match_id, team_id, metric_id, value) for metric_id, value in values.items())

    play(visuals.EXCLUDED_MATCH, "CAN", "QAT", (99, 99), (999, 999), (90, 10))
    play("m0", "CAN", "M0", (6, 7), (200, 100), (60, 40))
    play("m1", "QAT", "M1", (5, 5), (100, 100), (50, 50))
    for number in range(2, men - 2, 2):
        play(f"m{number}", f"M{number}", f"M{number + 1}", (1, 1), (100, 100), (50, 50))
    for number in range(0, 11, 2):
        away = f"W{number + 1}" if number < 10 else "CAN-W"
        play(f"w{number}", f"W{number}", away, (1, 1), (100, 100), (50, 50))

    with duckdb.connect(str(path)) as connection:
        connection.execute("create table dim_team (team_id varchar, team_name varchar, team_set varchar)")
        connection.executemany("insert into dim_team values (?, ?, ?)", [(key, key, group) for key, group in teams])
        connection.execute(
            "create table fct_team_match_metric (match_id varchar, team_id varchar, metric_id varchar, value double)"
        )
        connection.executemany("insert into fct_team_match_metric values (?, ?, ?, ?)", facts)


def test_rank_teams_leaves_out_qatar_and_adjusts_pressures(tmp_path):
    """The Qatar match counts for neither team, and pressures use the opponent's possession."""
    database = tmp_path / "facts.duckdb"
    _write_facts(database)
    rankings = visuals.rank_teams(replace(Paths(), database=database))
    high_press = rankings["men", HIGH_PRESS]
    assert (high_press.value, high_press.rank, high_press.matches) == (6.0, 2, 1)
    assert high_press.values["QAT"] == 5.0
    assert rankings["men", PRESSURES].value == 200 / 40 * 50
    assert set(rankings["women", HIGH_PRESS].values) == {"CAN-W", *(f"W{n}" for n in range(11))}


def test_rank_teams_stops_if_a_team_is_missing(tmp_path):
    """A rank out of 46 must never be shown as a rank out of 48."""
    database = tmp_path / "facts.duckdb"
    _write_facts(database, men=46)
    with pytest.raises(ExportError, match="46 men's teams, not 48"):
        visuals.rank_teams(replace(Paths(), database=database))


def _rankings(women_ranks=None):
    """Rebuild rankings that match the control values, with chosen women's ranks."""
    men = {row["metric_id"]: (row["value"], row["rank"]) for row in CONTROL["ranks"]}
    averages = CONTROL["paris_2024"]["canada_averages"]
    rankings = {}

    def add(team_set, metric_id, value, rank):
        others = {f"T{n}": value + (1 if n < rank - 1 else -1) for n in range(team_set.size - 1)}
        rankings[team_set.key, metric_id] = Ranking({}, {team_set.canada: value, **others}, team_set.canada, 4)

    for metric_id in (*(row[0] for row in STRIP_ROWS), PRESSURES):
        add(MEN, metric_id, *men[metric_id])
    for metric_id, *_ in STRIP_ROWS:
        add(WOMEN, metric_id, averages[metric_id.rsplit(".", 1)[-1]], (women_ranks or {}).get(metric_id, 1))
    return rankings


def test_a_rank_that_differs_from_the_control_values_stops_the_export():
    """The right numbers pass. One changed rank does not."""
    rankings = _rankings()
    visuals.check_ranks(rankings, CONTROL)
    high_press = rankings["men", HIGH_PRESS]
    rankings["men", HIGH_PRESS] = replace(high_press, values={**high_press.values, "T40": 99.0})
    with pytest.raises(ExportError, match="high_press"):
        visuals.check_ranks(rankings, CONTROL)


# --- The women's rule ---


@pytest.mark.parametrize(
    ("rank", "headline"),
    [(1, "Yes, they pressed high"), (4, "Yes, they pressed high"), (5, "In between"), (8, "In between"), (9, "Not often")],
)
def test_womens_press_rule(rank, headline):
    """Top is 1st to 4th, middle is 5th to 8th, bottom is 9th to 12th."""
    verdict = visuals.women_verdicts(_rankings({HIGH_PRESS: rank, COUNTER_PRESS: 6}), None)["press"]
    assert verdict["headline"] == headline
    assert verdict["evidence"] == f"{visuals.ordinal(rank)} of 12 for time in a high press, 6th for counter-press"


@pytest.mark.parametrize(
    ("transition", "goals", "headline"),
    [
        (4, 4, "Yes, and it paid off"),
        (4, 5, "Half: the breaks came, the goals didn't"),
        (5, 1, "Not clearly"),
        (12, 12, "Not clearly"),
    ],
)
def test_womens_attack_rule(transition, goals, headline):
    """Transition decides first, then goals."""
    verdict = visuals.women_verdicts(_rankings({TRANSITION: transition, GOALS: goals}), None)["attack_quickly"]
    assert verdict["headline"] == headline


@pytest.mark.parametrize(
    ("canada", "opponents", "headline"),
    [
        (28.25, 27.75, "Yes, as compact as opponents"),
        (20.0, 28.0, "Yes, as compact as opponents"),
        (29.0, 28.0, "Yes, as compact as opponents"),
        (29.25, 28.0, "Looser than opponents"),
    ],
)
def test_womens_compact_rule(canada, opponents, headline):
    """Within 1 m, or shorter, counts as compact."""
    shapes = {"blocks": [{"block": "mid", "canada": {"length_m": canada}, "opponents": {"length_m": opponents}}]}
    assert visuals.women_verdicts(_rankings(), shapes)["compact"]["headline"] == headline


# --- Shapes ---


@pytest.fixture
def readings():
    """The men's committed readings and the women's control values, as the export sees them."""
    men = extract_shapes.load_readings(extract_shapes.READINGS_PATH)
    women = [
        ShapeReading(match_id, team_id, block, *(float(number) for number in numbers["shape"][block]), 28, "url")
        for match_id, teams in CONTROL["paris_2024"]["matches"].items()
        for team_id, numbers in teams.items()
        for block in SHAPE_BLOCKS
    ]
    return {"men": [row for row in men if row.match_id != visuals.EXCLUDED_MATCH], "women": women}


def test_committed_shapes_pass_the_checks(readings):
    """Five reports were read, and both checks pass."""
    committed = extract_shapes.load_readings(extract_shapes.READINGS_PATH)
    assert len(committed) == 30
    assert all(reading.page > 0 for reading in committed)
    assert extract_shapes.find_rule_breaks(committed) == []
    assert visuals.shape_problems(readings, CONTROL) == []


def test_compact_verdicts(readings):
    """The numbers in the evidence lines come from the averages."""
    shapes = {item.key: visuals.average_shapes(readings[item.key], item) for item in visuals.TEAM_SETS}
    assert visuals.men_verdicts(_rankings(), shapes["men"])["compact"]["evidence"] == (
        "As short as opponents in the mid block, with a line 5 m higher"
    )
    assert visuals.women_verdicts(_rankings(), shapes["women"])["compact"]["evidence"] == (
        "28 m long in the mid block, opponents 28 m"
    )


def test_a_line_height_that_does_not_fall_breaks_the_rule(readings):
    """Swapping two numbers in one block is caught."""
    low = next(row for row in readings["men"] if row.block == "low")
    changed = [replace(row, line_height_m=60.0) if row is low else row for row in readings["men"]]
    assert len(extract_shapes.find_rule_breaks(changed)) == 1
    assert visuals.shape_problems({**readings, "men": changed}, CONTROL)


def test_shapes_that_differ_from_the_control_values_stop_the_export(readings):
    """A misread width passes the rule, but not the control values."""
    first = readings["men"][0]
    changed = [replace(first, width_m=first.width_m + 1), *readings["men"][1:]]
    with pytest.raises(ExportError, match="shapes differ"):
        visuals.shape_problems({**readings, "men": changed}, CONTROL)


def test_a_failed_eye_check_removes_the_file_and_marks_the_row_pending(tmp_path, monkeypatch, readings):
    """An older block_shapes.json must not stay behind."""
    (tmp_path / visuals.BLOCK_SHAPES_NAME).write_text("{}")
    monkeypatch.setattr(extract_shapes, "EYE_CHECK_PASSED", False)
    monkeypatch.setattr(visuals, "rank_teams", lambda paths: _rankings())
    monkeypatch.setattr(visuals, "load_shapes", lambda paths: readings)
    monkeypatch.setattr(visuals, "build_rank_strips", lambda rankings, run_id: EXPORTED["rank_strips.json"])
    outputs, problems = visuals.export(replace(Paths(), output_dir=tmp_path), "run")
    assert problems == ["The check by eye failed"]
    assert not (tmp_path / visuals.BLOCK_SHAPES_NAME).exists()
    compact = outputs[visuals.SCORECARD_NAME]["rows"][2]
    assert (compact["men"]["status"], compact["women"]["status"]) == ("pending", "pending")


def _report(labels_per_block):
    """Build the text and labels of a two-team report."""
    pages = ["Canada 1 - 2 Morocco\nGroup A - Match 1"]
    labels = {}
    for number, team in enumerate(("Canada", "Morocco"), start=2):
        pages.append(f"date\n{SHAPE_HEADER} {team}\n{SHAPE_COLUMNS}")
        labels[number] = [
            Label(metres, column / 3 + x, y)
            for column in range(3)
            for metres, x, y in labels_per_block[column]
        ]
    return pages, labels


def test_read_report_uses_the_position_of_each_number():
    """Width is above the box, length to its left and line height to its right."""
    blocks = [[(38, 0.15, 0.4), (35, 0.05, 0.5), (line, 0.25, 0.8)] for line in (49, 35, 16)]
    teams = {"Canada": "CAN", "Morocco": "MAR"}
    found = extract_shapes.read_report("m", "url", teams, *_report(blocks))
    assert len(found) == 6
    assert [getattr(found[0], part) for part in SHAPE_PARTS] == [38.0, 35.0, 49.0]
    assert (found[0].page, found[3].page) == (2, 3)
    with pytest.raises(ShapeError, match="low block for Canada"):
        extract_shapes.read_report("m", "url", teams, *_report([*blocks[:2], blocks[2][:2]]))


def test_readings_survive_the_csv(tmp_path, readings):
    """What is written is what is read back."""
    path = tmp_path / "readings.csv"
    extract_shapes.write_readings(readings["men"], path)
    assert extract_shapes.load_readings(path) == readings["men"]
