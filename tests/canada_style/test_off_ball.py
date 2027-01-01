"""Tests for the off-ball picture: teams, direction, measures and what the camera can't see."""

import pytest

from ai.canada_style.moments.extract_goal_actions import Action, RawMatch
from ai.canada_style.moments.off_ball import (
    Player,
    count_goal_side,
    describe_off_ball,
    in_view,
    nearest_opponent,
    read_frame,
)

VIEW = [40, 0, 120, 0, 120, 80, 40, 80]


def _dot(x: float, y: float, teammate: bool, actor: bool = False, keeper: bool = False) -> dict:
    return {"location": [x, y], "teammate": teammate, "actor": actor, "keeper": keeper}


# Canada has the ball at (60, 40), with three opponents ahead. The third is the goalkeeper.
FRAME = [_dot(60, 40, True, actor=True), _dot(70, 40, False), _dot(100, 43, False), _dot(118, 40, False, keeper=True)]


def _action(category: str = "pass", end: tuple[float, float] | None = (100, 40)) -> Action:
    return Action("key", "pass", category, True, "Test Player", 5, (60, 40), end, "Test", 0.1)


def _match(view: list[float] | None = VIEW, shot: dict | None = None, frames: bool = True) -> RawMatch:
    goal = {"id": "goal", "team": {"name": "Canada"}, "location": [108, 40]} | ({"shot": shot} if shot else {})
    return RawMatch("1", [goal], {"key": {"freeze_frame": FRAME, "visible_area": view}} if frames else {}, {})


def test_opponent_on_the_ball_flips_teams_and_coordinates():
    """`teammate` means the opponent's teammate, and their goal is at the other end."""
    frame = [_dot(20, 30, True, actor=True), _dot(10, 40, True, keeper=True), _dot(25, 35, False)]
    assert read_frame(frame, canada_on_ball=False) == [
        Player(100, 50, canada=False, on_ball=True, keeper=False),
        Player(110, 40, canada=False, on_ball=False, keeper=True),
        Player(95, 45, canada=True, on_ball=False, keeper=False),
    ]


def test_canada_on_the_ball_changes_nothing():
    """Teammates are Canada and coordinates stay as they are."""
    assert read_frame(FRAME, canada_on_ball=True)[:2] == [
        Player(60, 40, canada=True, on_ball=True, keeper=False),
        Player(70, 40, canada=False, on_ball=False, keeper=False),
    ]


def test_measures_at_a_pass():
    """Three opponents ahead of the ball, two of them no longer ahead after it, and 3 yards at the end."""
    off_ball = describe_off_ball(_match(), _action(), "goal")
    assert (off_ball.source, off_ball.visible_players) == ("360", 4)
    assert (off_ball.opponents_goal_side, off_ball.opponents_bypassed, off_ball.receiver_space) == (3, 2, 3.0)


def test_space_is_unknown_when_the_pass_ends_outside_the_view():
    """The nearest visible opponent would be misleading, so there is no number and the note says why."""
    off_ball = describe_off_ball(_match(view=[40, 0, 90, 0, 90, 80, 40, 80]), _action(), "goal")
    assert off_ball.receiver_space is None
    assert "outside the view" in off_ball.note


def test_a_carry_has_no_receiver_and_a_ball_win_no_end():
    """Only passes have receiver space. A ball win takes nobody out."""
    carry = describe_off_ball(_match(), _action("carry"), "goal")
    win = describe_off_ball(_match(), _action("ball_win", end=None), "goal")
    assert (carry.opponents_bypassed, carry.receiver_space) == (2, None)
    assert (win.opponents_goal_side, win.opponents_bypassed, win.receiver_space) == (3, None, None)


def test_shot_frame_is_the_second_choice():
    """Labelled as at the shot, with the shooter added, and nothing claimed about the key moment."""
    dots = [
        {"location": [116, 40], "teammate": False, "position": {"name": "Goalkeeper"}},
        {"location": [100, 30], "teammate": True, "position": {"name": "Left Wing"}},
    ]
    off_ball = describe_off_ball(_match(shot={"freeze_frame": dots}, frames=False), _action(), "goal")
    assert (off_ball.source, off_ball.visible_players, off_ball.opponents_goal_side) == ("shot_frame", 3, 1)
    assert (off_ball.opponents_bypassed, off_ball.receiver_space) == (None, None)
    assert [player.on_ball for player in off_ball.players] == [False, False, True]
    assert "At the shot" in off_ball.note


def test_no_frame_at_all():
    """No players are invented."""
    off_ball = describe_off_ball(_match(frames=False), _action(), "goal")
    assert (off_ball.source, off_ball.players, off_ball.visible_players) == ("not_available", (), None)


@pytest.mark.parametrize(("view", "expected"), [(VIEW, True), ([0, 0, 30, 0, 30, 80, 0, 80], False), (None, False)])
def test_in_view(view, expected):
    """Without a view, nothing is known to have been seen."""
    assert in_view(view, (100, 40)) == expected


def test_no_visible_opponents():
    """Nobody visible gives no distance, not zero."""
    canada_only = [Player(60, 40, canada=True, on_ball=True, keeper=False)]
    assert nearest_opponent(canada_only, (60, 40)) is None
    assert count_goal_side(canada_only, (60, 40)) == 0
