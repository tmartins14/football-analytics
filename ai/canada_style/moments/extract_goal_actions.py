"""extract_goal_actions — reads Canada's goals and the actions before them from StatsBomb open data.

All coordinates that leave this module are in Canada's direction of attack:
x runs from 0 to 120 towards the opponent's goal, y from 0 to 80.
"""

from dataclasses import dataclass

import requests
from statsbombpy import sb

from statsbomb.extract_xt import XT_GRID
from statsbomb.utils import build_nickname_lookup, load_360_frames, parse_timestamp

PITCH_LENGTH, PITCH_WIDTH = 120.0, 80.0
WINDOW_SECONDS = 20.0
SHOOTOUT_PERIOD = 5
OPEN_DATA_URL = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"
EVENTS_PAGE_URL = "https://github.com/statsbomb/open-data/blob/master/data/events"
TIMEOUT_SECONDS = 120

# match_id: (competition and year, team)
MATCHES = {
    "3939978": ("Copa América 2024", "men"),
    "3942229": ("Copa América 2024", "men"),
    "3943076": ("Copa América 2024", "men"),
    "3857281": ("World Cup 2022", "men"),
    "3857276": ("World Cup 2022", "men"),
    "3893807": ("Women's World Cup 2023", "women"),
}

# StatsBomb's spelling to the one in contracts/control_values.json, and a single name it repeats.
NAME_SPELLINGS = {"Ismael Koné": "Ismaël Koné", "Quinn Quinn": "Quinn"}

START_TYPES = {
    "Regular Play": "open_play",
    "From Counter": "open_play",
    "From Kick Off": "open_play",
    "From Throw In": "throw_in",
    "From Corner": "corner",
    "From Free Kick": "free_kick",
    "From Goal Kick": "goalkeeper",
    "From Keeper": "goalkeeper",
}

ACTION_TYPES = {
    "Pass": "pass",
    "Carry": "carry",
    "Ball Recovery": "ball_win",
    "Interception": "ball_win",
    "Clearance": "clearance",
    "Shot": "shot",
    "Own Goal For": "own_goal",
}
SET_PASSES = {
    "Corner": ("corner", "takes the corner"),
    "Throw-in": ("throw_in", "takes the throw-in"),
    "Free Kick": ("free_kick", "takes the free kick"),
}
FAILED_INTERCEPTIONS = {"Lost", "Lost In Play", "Lost Out"}


class MomentError(RuntimeError):
    """The event data is not what the rule or the contract allows."""


Point = tuple[float, float]


@dataclass(frozen=True)
class RawMatch:
    """One match as StatsBomb publishes it. frames is empty when there is no 360 data."""

    match_id: str
    events: list[dict]
    frames: dict[str, dict]
    names: dict[int, str]


@dataclass(frozen=True)
class Action:
    """One on-ball action before a goal, or the goal itself.

    category is what the key moment would be called. gain is the rule's score,
    or None for an action the rule does not score.
    """

    event_id: str
    type: str
    category: str | None
    by_canada: bool
    player: str | None
    seconds_before_goal: float
    start: Point
    end: Point | None
    label: str
    gain: float | None


@dataclass(frozen=True)
class Goal:
    """One Canada goal and the actions in the window before it. The goal is the last action."""

    goal_id: str
    match_id: str
    team: str
    opponent: str
    competition: str
    scorer: str
    own_goal: bool
    minute: int
    start_type: str
    seconds_in_possession: float
    source_url: str
    actions: tuple[Action, ...]


def load_match(match_id: str) -> RawMatch:
    """Download one match.

    Args:
        match_id: StatsBomb match ID.

    Returns:
        Its events, 360 frames and display names.

    Raises:
        requests.RequestException: A download failed.
    """
    number = int(match_id)
    events = list(sb.events(match_id=number, fmt="dict").values())
    return RawMatch(match_id, events, _load_frames(number), build_nickname_lookup(number))


def _load_frames(match_id: int) -> dict[str, dict]:
    """Load 360 frames, reading the raw file if the library can't. A 404 means the match has none."""
    try:
        return load_360_frames(match_id)
    except requests.RequestException:
        response = requests.get(f"{OPEN_DATA_URL}/three-sixty/{match_id}.json", timeout=TIMEOUT_SECONDS)
    if response.status_code == requests.codes.not_found:
        return {}
    response.raise_for_status()
    return {frame["event_uuid"]: frame for frame in response.json()}


def flip(point: Point) -> Point:
    """Turn a point from one team's direction of attack to the other's.

    Args:
        point: x and y on the pitch.

    Returns:
        The same spot seen from the other end.
    """
    return PITCH_LENGTH - point[0], PITCH_WIDTH - point[1]


def rounded(point: Point) -> Point:
    """Round a point to StatsBomb's one decimal.

    Args:
        point: x and y on the pitch.

    Returns:
        The rounded point.
    """
    return round(point[0], 1), round(point[1], 1)


def zone_value(point: Point) -> float:
    """Look up the chance of scoring from a spot in XT_GRID.

    Args:
        point: x and y in the attacking team's direction.

    Returns:
        The grid value of the zone. The far edges belong to the last zone.
    """
    rows, columns = len(XT_GRID), len(XT_GRID[0])
    row = min(int(point[1] / PITCH_WIDTH * rows), rows - 1)
    column = min(int(point[0] / PITCH_LENGTH * columns), columns - 1)
    return XT_GRID[row][column]


def short_name(name: str) -> str:
    """Drop the first name.

    Args:
        name: Display name, such as "Dayne St. Clair".

    Returns:
        The rest of the name, or the whole name if it is a single word.
    """
    return name.partition(" ")[2] or name


def is_canada(event: dict) -> bool:
    """Say whether Canada made an event.

    Args:
        event: StatsBomb event.

    Returns:
        True for the men's and the women's team.
    """
    return event["team"]["name"] in ("Canada", "Canada Women's")


def _is_goal(event: dict) -> bool:
    """True for a goal that counts for Canada, leaving out shoot-outs."""
    if event["period"] == SHOOTOUT_PERIOD or not is_canada(event):
        return False
    kind = event["type"]["name"]
    return kind == "Own Goal For" or (kind == "Shot" and event["shot"]["outcome"]["name"] == "Goal")


def _player_name(match: RawMatch, event: dict) -> str | None:
    """Display name of the player who made an event."""
    if "player" not in event:
        return None
    name = match.names.get(event["player"]["id"], event["player"]["name"])
    return NAME_SPELLINGS.get(name, name)


def _is_kept(event: dict) -> bool:
    """True for the on-ball actions to show. Failed ball wins are left out."""
    if event["type"]["name"] == "Interception":
        outcome = event.get("interception", {}).get("outcome", {}).get("name")
        return outcome not in FAILED_INTERCEPTIONS
    if event.get("ball_recovery", {}).get("recovery_failure"):
        return False
    return event["type"]["name"] in ACTION_TYPES and "location" in event


def _end_location(event: dict) -> Point | None:
    """Where a pass, carry or shot ended. Shots can also have a height, which is dropped."""
    location = event.get(event["type"]["name"].lower(), {}).get("end_location")
    return (location[0], location[1]) if location else None


def _describe(event: dict, kind: str, who: str) -> tuple[str | None, str]:
    """Category and label of an action."""
    if kind == "carry":
        return "carry", f"{who} carries the ball"
    if kind == "ball_win":
        return "ball_win", f"{who} wins the ball"
    if kind == "clearance":
        return None, f"{who} clears"
    if kind == "own_goal":
        return None, f"{who} scores an own goal"
    if kind == "shot":
        scored = event["shot"]["outcome"]["name"] == "Goal"
        return None, f"{who} scores" if scored else f"{who} shoots"

    details = event["pass"]
    category, verb = "pass", "passes"
    if details.get("type", {}).get("name") in SET_PASSES:
        category, verb = SET_PASSES[details["type"]["name"]]
    elif details.get("cross"):
        category, verb = "cross", "crosses"
    # StatsBomb gives a pass an outcome only when it was not completed.
    return category, f"{who} {verb}" + (", not completed" if "outcome" in details else "")


def _score(event: dict, kind: str, start: Point, end: Point | None) -> float | None:
    """The rule's step 2: gain of a completed pass, carry or ball win. None for anything else."""
    if kind == "ball_win":
        return zone_value(start)
    if end and (kind == "carry" or (kind == "pass" and "outcome" not in event["pass"])):
        # Rounded as in extract_xt, so equal gains tie.
        return round(zone_value(end) - zone_value(start), 8)
    return None


def _build_action(
    match: RawMatch, event: dict, goal: dict, scorer_id: int | None, first_shot_index: int | None
) -> Action:
    """Turn one event into an action, scored by the rule's steps 2 to 5."""
    kind = ACTION_TYPES[event["type"]["name"]]
    by_canada = is_canada(event)
    start, end = (event["location"][0], event["location"][1]), _end_location(event)
    if not by_canada:
        start, end = flip(start), flip(end) if end else None

    player = _player_name(match, event)
    if kind == "own_goal":
        # Credited to Canada without a player. The matching event names who scored it.
        by_canada = False
        [against] = [
            other
            for other in match.events
            if other["type"]["name"] == "Own Goal Against" and abs(other["index"] - event["index"]) == 1
        ]
        player = _player_name(match, against)

    seconds = parse_timestamp(goal["timestamp"]) - parse_timestamp(event["timestamp"])
    category, label = _describe(event, kind, short_name(player) if player else "Unknown player")
    final_touch = scorer_id is not None and event["player"]["id"] == scorer_id and seconds <= 2
    rebound = kind == "ball_win" and first_shot_index is not None and event["index"] > first_shot_index
    scored = by_canada and not final_touch and not rebound
    return Action(
        event_id=event["id"],
        type=kind,
        category=category,
        by_canada=by_canada,
        player=player,
        seconds_before_goal=round(seconds, 3),
        start=rounded(start),
        end=rounded(end) if end else None,
        label=label,
        gain=_score(event, kind, start, end) if scored else None,
    )


def extract_goals(match: RawMatch) -> list[Goal]:
    """Find Canada's goals in a match, with the actions in the 20 seconds before each.

    Args:
        match: Events, frames and names of a match in MATCHES.

    Returns:
        One goal per goal scored for Canada, own goals included, shoot-outs left out.

    Raises:
        MomentError: A goal came from a play pattern the contract has no start type for.
    """
    competition, team = MATCHES[match.match_id]
    [opponent] = {event["team"]["name"] for event in match.events if not is_canada(event)}
    events = sorted(match.events, key=lambda event: event["index"])

    goals = []
    for goal in filter(_is_goal, events):
        goal_time = parse_timestamp(goal["timestamp"])
        own_goal = goal["type"]["name"] == "Own Goal For"
        scorer_id = None if own_goal else goal["player"]["id"]
        move = [event for event in events if event["possession"] == goal["possession"]]
        earlier_shots = [
            event["index"]
            for event in move
            if event["type"]["name"] == "Shot" and is_canada(event) and event["index"] < goal["index"]
        ]
        window = [
            event
            for event in events
            if event["period"] == goal["period"]
            and event["index"] <= goal["index"]
            and goal_time - parse_timestamp(event["timestamp"]) <= WINDOW_SECONDS
            and _is_kept(event)
        ]
        pattern = goal["play_pattern"]["name"]
        if pattern not in START_TYPES:
            raise MomentError(f"{match.match_id}, minute {goal['minute']}: no start type for play pattern {pattern!r}")
        goals.append(
            Goal(
                goal_id=f"{match.match_id}-{goal['minute']}",
                match_id=match.match_id,
                team=team,
                opponent=opponent.removesuffix(" Women's"),
                competition=competition,
                scorer="own goal" if own_goal else _player_name(match, goal),
                own_goal=own_goal,
                minute=goal["minute"],
                start_type=START_TYPES[pattern],
                seconds_in_possession=round(goal_time - parse_timestamp(move[0]["timestamp"]), 1),
                source_url=f"{EVENTS_PAGE_URL}/{match.match_id}.json",
                actions=tuple(
                    _build_action(match, event, goal, scorer_id, min(earlier_shots, default=None)) for event in window
                ),
            )
        )
    return goals
