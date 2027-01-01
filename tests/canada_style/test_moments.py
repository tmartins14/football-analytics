"""Tests for the key moments: the rule, the export, and the eight goals.

fixtures/goal_moments/ holds StatsBomb's events, 360 frames and names around each goal.
"""

import csv
import json
from collections import Counter
from pathlib import Path

import jsonschema
import pytest

from ai.canada_style.build import CONTROL_VALUES_PATH, SCHEMA_PATH, BuildError, Paths
from ai.canada_style.moments.extract_goal_actions import (
    ACTION_TYPES,
    MATCHES,
    Action,
    Goal,
    MomentError,
    RawMatch,
    extract_goals,
    flip,
    load_match,
    zone_value,
)
from ai.canada_style.moments.key_moment import (
    CATEGORY_NOUNS,
    build_output,
    find_moments,
    pick_key_moment,
    select_actions,
    write_tables,
)

FIXTURES = Path(__file__).parent / "fixtures" / "goal_moments"
CONTROL = json.loads(CONTROL_VALUES_PATH.read_text(encoding="utf-8"))


def _load_fixture(match_id: str) -> RawMatch:
    saved = json.loads((FIXTURES / f"{match_id}.json").read_text(encoding="utf-8"))
    names = {int(player_id): name for player_id, name in saved["names"].items()}
    return RawMatch(match_id, saved["events"], saved["frames"], names)


@pytest.fixture(scope="module")
def output():
    """moments.json built from the fixtures."""
    return build_output(find_moments(list(MATCHES), _load_fixture), "test-run")


def _picks(content: dict) -> list[dict]:
    """The output in the shape of key_moments in control_values.json."""
    return [
        {
            "match_id": goal["match_id"],
            "scorer": goal["scorer"],
            "player": goal["actions"][goal["key_moment"]["action_order"] - 1]["player"],
            "category": goal["key_moment"]["category"],
            "close_call": goal["key_moment"]["close_call"],
        }
        for goal in content["goals"]
    ]


# --- The eight goals ---


def test_goals_by_tournament(output):
    """Eight goals: 4, 2 and 2. Shoot-out goals are not counted."""
    expected = CONTROL["goals"]
    assert len(output["goals"]) == expected["total"]
    assert Counter(goal["competition"] for goal in output["goals"]) == {
        "Copa América 2024": expected["men_2024"],
        "World Cup 2022": expected["men_2022"],
        "Women's World Cup 2023": expected["women_2023"],
    }
    starts = [goal["start_type"] for goal in output["goals"]]
    assert sum(start in ("throw_in", "corner", "free_kick") for start in starts) == (
        expected["from_throw_in_corner_or_free_kick"]
    )


def test_key_moments_match_the_control_values(output):
    """Same player, category and close call for every goal, in the same order."""
    assert _picks(output) == CONTROL["key_moments"]


def test_davies_goal(output):
    """The cross has the control coordinates and 15 visible players."""
    control = CONTROL["davies_2022"]
    [goal] = [goal for goal in output["goals"] if goal["match_id"] == control["match_id"]]
    cross = goal["actions"][goal["key_moment"]["action_order"] - 1]
    assert [cross["start"]["x"], cross["start"]["y"]] == control["cross_start"]
    assert [cross["end"]["x"], cross["end"]["y"]] == control["cross_end"]

    off_ball = goal["off_ball"]
    in_box = Counter(
        player["canada"] for player in off_ball["players"] if player["x"] >= 102 and 18 <= player["y"] <= 62
    )
    assert off_ball["source"] == "360"
    assert off_ball["visible_players"] == len(off_ball["players"]) == control["visible_players"]
    assert (in_box[False], in_box[True]) == (control["opponents_in_box"], control["canada_in_box"])


def test_everything_is_on_the_pitch_and_in_the_fixed_lists(output):
    """Coordinates stay in 120 x 80, and types and categories are known ones."""
    for goal in output["goals"]:
        points = [action[side] for action in goal["actions"] for side in ("start", "end") if action[side]]
        for point in points + goal["off_ball"]["players"]:
            assert 0 <= point["x"] <= 120 and 0 <= point["y"] <= 80
        assert {action["type"] for action in goal["actions"]} <= set(ACTION_TYPES.values())
        assert goal["key_moment"]["category"] in CATEGORY_NOUNS


def test_off_ball_source_by_match(output):
    """360 frames in 2022 and 2023, the shot's own frame in 2024, always with the visible count."""
    for goal in output["goals"]:
        off_ball = goal["off_ball"]
        assert off_ball["source"] == ("shot_frame" if goal["competition"].endswith("2024") else "360")
        assert goal["evidence"] == ("events_360" if off_ball["source"] == "360" else "events")
        assert f"{off_ball['visible_players']} of 22" in off_ball["note"]


def test_reasons_come_from_the_template(output):
    """The spec's sentence, with the runner-up named on a close call, and no claim of cause."""
    reasons = {goal["goal_id"]: goal["key_moment"]["why"] for goal in output["goals"]}
    assert reasons["3857281-1"] == (
        "Buchanan's cross raised Canada's chance of scoring more than any other action "
        "in the 20 seconds before the goal."
    )
    assert reasons["3857276-39"].endswith("It was a close call with Adekugbe's carry.")
    assert not any("cause" in reason for reason in reasons.values())


def test_own_goal_is_the_opponents_action(output):
    """The last action names the opponent, in Canada's direction of attack."""
    last = {goal["goal_id"]: goal["actions"][-1] for goal in output["goals"]}["3857276-39"]
    assert (last["type"], last["player"], last["by_canada"]) == ("own_goal", "Nayef Aguerd", False)
    assert last["start"]["x"] > 100


def test_committed_files_match_the_fixtures(output, tmp_path):
    """moments.json and the CSVs in git are what the code makes from the saved events."""
    committed = json.loads((Paths().output_dir / "moments.json").read_text(encoding="utf-8"))
    definitions = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))["$defs"]
    jsonschema.validate(committed, {"$ref": "#/$defs/moments", "$defs": definitions})
    assert committed["goals"] == output["goals"]

    write_tables(find_moments(list(MATCHES), _load_fixture), tmp_path)
    for name, rows in (("goals", 8), ("goal_actions", 69), ("goal_moments", 8)):
        written = (tmp_path / f"{name}.csv").read_text(encoding="utf-8")
        assert written == (Paths().moments_dir / f"{name}.csv").read_text(encoding="utf-8")
        assert len(list(csv.DictReader(written.splitlines()))) == rows


# --- The rule, on made-up actions ---


def _action(gain: float | None, kind: str = "pass", length: float = 10, name: str = "Test Player") -> Action:
    category = kind if kind in CATEGORY_NOUNS else None
    end = (50 + length, 40)
    return Action(f"{name}{gain}{kind}{length}", kind, category, True, name, 5, (50, 40), end, "Test", gain)


def _goal(*actions: Action) -> Goal:
    return Goal("1-1", "1", "men", "Test", "Test 2024", "Test", False, 1, "open_play", 9, "url", actions)


def test_zone_value_uses_the_last_zone_at_the_edges():
    """x = 120 and y = 80 stay inside the grid, and both sides of the pitch mirror."""
    assert zone_value((120, 80)) == zone_value((119, 79)) == zone_value((120, 0))
    assert zone_value((115, 40)) > zone_value((60, 40)) > zone_value((5, 40))


def test_highest_gain_wins_and_ties_go_to_the_later_action():
    """A tie is also a close call, with the earlier action as runner-up."""
    first, second = _action(0.02, name="First One"), _action(0.02, name="Second Two")
    key = pick_key_moment(_goal(first, second, _action(0.01)))
    assert (key.action, key.runner_up) == (second, first)


@pytest.mark.parametrize(("second_gain", "close"), [(0.021, True), (0.02, False), (None, False)])
def test_close_call_is_under_one_and_a_half_times(second_gain, close):
    """0.03 against 0.02 is exactly 1.5 times, so not close."""
    key = pick_key_moment(_goal(_action(0.03), _action(second_gain, "carry")))
    assert (key.runner_up is not None) == close


def test_no_gain_means_no_key_moment():
    """Actions that gain nothing are dropped, so nothing is left to pick."""
    with pytest.raises(MomentError, match="no action raised"):
        pick_key_moment(_goal(_action(0.0), _action(-0.1), _action(None, "shot")))


def test_final_touches_and_rebounds_are_not_scored():
    """Koné's and David's ball wins after a saved shot, and David's last carry, get no gain."""
    kone, david = extract_goals(_load_fixture("3943076"))
    wins = [action.gain for goal in (kone, david) for action in goal.actions if action.type == "ball_win"]
    assert wins == [None, None]
    [peru] = extract_goals(_load_fixture("3939978"))
    [carry] = [action for action in peru.actions if action.label == "David carries the ball"]
    assert carry.gain is None


def test_rebound_by_a_teammate_is_not_scored():
    """Rule 4 applies to any Canada player, not only the scorer."""
    match = _load_fixture("3943076")
    [win] = [event for event in match.events if event["index"] == 694]
    win["player"] = {"id": -1, "name": "Someone Else"}
    kone, _ = extract_goals(match)
    assert [action.gain for action in kone.actions if action.player == "Someone Else"] == [None]


def test_opponents_and_shots_are_never_scored():
    """Only Canada's completed passes, carries and ball wins have a gain."""
    for match_id in MATCHES:
        for goal in extract_goals(_load_fixture(match_id)):
            assert all(action.seconds_before_goal <= 20 for action in goal.actions)
            for action in goal.actions:
                if not action.by_canada or action.type in ("shot", "own_goal", "clearance"):
                    assert action.gain is None


# --- The export ---


def test_export_keeps_the_last_twelve():
    """Fifteen actions become the last twelve."""
    actions = tuple(_action(0.001 * order) for order in range(1, 16))
    key = pick_key_moment(_goal(*actions))
    assert select_actions(actions, key) == list(actions[3:])


def test_export_starts_from_an_early_key_moment_without_the_shortest_carries():
    """The key moment is second of fifteen, so two of the thirteen carries after it are dropped."""
    early = _action(0.5)
    carries = [_action(None, "carry", length) for length in range(1, 14)]
    actions = (_action(0.001), early, *carries)
    assert select_actions(actions, pick_key_moment(_goal(*actions))) == [early, *carries[2:]]


def test_too_many_actions_fail():
    """Passes are never dropped, so an early key moment followed by 13 passes stops the build."""
    actions = (_action(0.5), *[_action(None, length=length) for length in range(1, 14)])
    with pytest.raises(MomentError, match="14 actions"):
        select_actions(actions, pick_key_moment(_goal(*actions)))


def test_output_must_follow_the_contract():
    """Seven goals break the contract."""
    with pytest.raises(BuildError, match="breaks the contract"):
        build_output(find_moments(list(MATCHES), _load_fixture)[1:], "test-run")


def test_flip_turns_a_point_around():
    """One team's penalty spot is the other's."""
    assert flip((108, 40)) == (12, 40)


@pytest.mark.integration
def test_live_data_gives_the_same_key_moments():
    """StatsBomb's current files still give the control values."""
    assert _picks(build_output(find_moments(list(MATCHES), load_match), "live")) == CONTROL["key_moments"]
