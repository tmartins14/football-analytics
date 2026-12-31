"""off_ball — reads player positions at the key moment, or at the shot, from StatsBomb frames.

Frames do not name players, so nothing here attaches a name to a position.
"""

import math
from dataclasses import dataclass

from ai.canada_style.moments.extract_goal_actions import Action, Point, RawMatch, flip, is_canada, rounded

ALL_PLAYERS = 22
PASSES = ("pass", "cross", "throw_in", "corner", "free_kick")


@dataclass(frozen=True)
class Player:
    """One visible player, in Canada's direction of attack."""

    x: float
    y: float
    canada: bool
    on_ball: bool
    keeper: bool


@dataclass(frozen=True)
class OffBall:
    """The off-ball picture. A measure is None when the frame can't answer it."""

    source: str
    players: tuple[Player, ...]
    opponents_goal_side: int | None
    opponents_bypassed: int | None
    receiver_space: float | None
    note: str

    @property
    def visible_players(self) -> int | None:
        """Number of players in the frame, or None without a frame."""
        return len(self.players) or None


def read_frame(freeze_frame: list[dict], canada_on_ball: bool) -> list[Player]:
    """Read a 360 frame into Canada's teams and direction.

    `teammate` and the coordinates are relative to the player on the ball. When
    that is an opponent, both are turned around.

    Args:
        freeze_frame: Players with location, teammate, actor and keeper.
        canada_on_ball: Whether the player on the ball plays for Canada.

    Returns:
        Every visible player.
    """
    players = []
    for dot in freeze_frame:
        point = (dot["location"][0], dot["location"][1])
        x, y = point if canada_on_ball else flip(point)
        players.append(Player(x, y, dot["teammate"] == canada_on_ball, dot["actor"], dot["keeper"]))
    return players


def read_shot_frame(shot: dict) -> list[Player]:
    """Read a shot's own freeze frame. It leaves out the shooter, who is added from the shot.

    Args:
        shot: StatsBomb shot event with a freeze frame.

    Returns:
        Every visible player, the shooter included.
    """
    dots = [
        {
            "location": dot["location"],
            "teammate": dot["teammate"],
            "actor": False,
            "keeper": dot["position"]["name"] == "Goalkeeper",
        }
        for dot in shot["shot"]["freeze_frame"]
    ]
    dots.append({"location": shot["location"], "teammate": True, "actor": True, "keeper": False})
    return read_frame(dots, is_canada(shot))


def count_goal_side(players: list[Player], ball: Point) -> int:
    """Count opponents between the ball and the goal, the goalkeeper included.

    Args:
        players: Visible players.
        ball: Where the ball is.

    Returns:
        Visible opponents nearer to the goal line than the ball.
    """
    return sum(not player.canada and player.x > ball[0] for player in players)


def nearest_opponent(players: list[Player], point: Point) -> float | None:
    """Measure the space around a point.

    Args:
        players: Visible players.
        point: Where to measure from.

    Returns:
        Yards to the nearest visible opponent, or None if none is visible.
    """
    distances = [math.dist((player.x, player.y), point) for player in players if not player.canada]
    return round(min(distances), 1) if distances else None


def in_view(visible_area: list[float] | None, point: Point) -> bool:
    """Say whether the camera saw a spot.

    Args:
        visible_area: Corners of the 360 frame's view as x1, y1, x2, y2 and so on, or None if not given.
        point: The spot, in the same direction of attack.

    Returns:
        True if the point is inside the view. False without a view.
    """
    corners = list(zip(visible_area[::2], visible_area[1::2])) if visible_area else []
    inside = False
    # Count the edges a horizontal line from the point crosses. An odd number means inside.
    for (x1, y1), (x2, y2) in zip(corners, corners[1:] + corners[:1]):
        if (y1 > point[1]) != (y2 > point[1]) and point[0] < x1 + (point[1] - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def _round_players(players: list[Player]) -> tuple[Player, ...]:
    """Round positions for the output, after every measure has been taken."""
    return tuple(
        Player(*rounded((player.x, player.y)), player.canada, player.on_ball, player.keeper) for player in players
    )


def _note(when: str, visible: int) -> str:
    """The visible count and its limit, which always travel with the picture."""
    return (
        f"{when} {visible} of {ALL_PLAYERS} players are visible. "
        "A player outside the camera view is unknown, not absent."
    )


def describe_off_ball(match: RawMatch, key_action: Action, goal_event_id: str) -> OffBall:
    """Build the off-ball picture for a key moment.

    Uses the 360 frame at the key moment, then the shot's own freeze frame, then
    nothing. The shot frame shows a later moment, so it can't say how many
    opponents the key moment took out or how much space the receiver had.

    Args:
        match: The match, with its frames.
        key_action: The key moment. Always a Canada action.
        goal_event_id: Event that scored the goal.

    Returns:
        The players and the measures.
    """
    if key_action.event_id in match.frames:
        frame = match.frames[key_action.event_id]
        players = read_frame(frame["freeze_frame"], key_action.by_canada)
        goal_side = count_goal_side(players, key_action.start)
        end = key_action.end
        note = _note("At the start of the key moment.", len(players))
        space = None
        if end and key_action.category in PASSES:
            if in_view(frame.get("visible_area"), end):
                space = nearest_opponent(players, end)
            else:
                # The nearest visible opponent could be far from the nearest one.
                note += " The pass ended outside the view, so the receiver's space is not known."
        return OffBall(
            source="360",
            players=_round_players(players),
            opponents_goal_side=goal_side,
            opponents_bypassed=goal_side - count_goal_side(players, end) if end else None,
            receiver_space=space,
            note=note,
        )

    [goal] = [event for event in match.events if event["id"] == goal_event_id]
    if goal.get("shot", {}).get("freeze_frame"):
        players = read_shot_frame(goal)
        return OffBall(
            source="shot_frame",
            players=_round_players(players),
            opponents_goal_side=count_goal_side(players, (goal["location"][0], goal["location"][1])),
            opponents_bypassed=None,
            receiver_space=None,
            note=_note("At the shot, not at the key moment.", len(players)),
        )

    return OffBall("not_available", (), None, None, None, "No player positions are available for this goal.")
