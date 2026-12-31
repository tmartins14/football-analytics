"""key_moment — picks the key moment before each Canada goal and writes moments.json.

Usage:
    python -m ai.canada_style.moments.key_moment   # what `make canada-moments` runs
"""

import csv
import io
import json
import sys
import time
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

import jsonschema
import requests

from ai.canada_style.build import SCHEMA_PATH, BuildError, Paths, start_run, transform, write_json
from ai.canada_style.fetch import FetchError, elapsed_ms, fetch_all, write_atomic
from ai.canada_style.moments.extract_goal_actions import (
    MATCHES,
    Action,
    Goal,
    MomentError,
    Point,
    extract_goals,
    load_match,
    short_name,
)
from ai.canada_style.moments.off_ball import OffBall, describe_off_ball

OUTPUT_NAME = "moments.json"
CLOSE_CALL_RATIO = 1.5
MAX_ACTIONS = 12
SET_STARTS = ("throw_in", "corner", "free_kick")
CATEGORY_NOUNS = {
    "ball_win": "ball win",
    "pass": "pass",
    "cross": "cross",
    "carry": "carry",
    "throw_in": "throw-in",
    "corner": "corner",
    "free_kick": "free kick",
}


@dataclass(frozen=True)
class KeyMoment:
    """The action the rule picked. runner_up is set only on a close call."""

    action: Action
    runner_up: Action | None
    why: str


@dataclass(frozen=True)
class GoalMoment:
    """Everything known about one goal."""

    goal: Goal
    key: KeyMoment
    off_ball: OffBall


def _possessive(action: Action) -> str:
    """Name an action, such as "Buchanan's cross"."""
    who = f"{short_name(action.player)}'s" if action.player else "Canada's"
    return f"{who} {CATEGORY_NOUNS[action.category]}"


def pick_key_moment(goal: Goal) -> KeyMoment:
    """Apply the rule's steps 5 to 7 to the scored actions.

    Args:
        goal: Goal with the actions before it, in order.

    Returns:
        The action with the highest gain, the later one on a tie, and the
        second if the first gained less than 1.5 times as much.

    Raises:
        MomentError: No action raised Canada's chance of scoring.
    """
    gaining = [(action.gain, order, action) for order, action in enumerate(goal.actions) if (action.gain or 0) > 0]
    if not gaining:
        raise MomentError(f"{goal.goal_id}: no action raised Canada's chance of scoring")
    ranked = [action for *_, action in sorted(gaining, key=lambda scored: scored[:2], reverse=True)]
    top = ranked[0]
    runner_up = ranked[1] if len(ranked) > 1 and top.gain < CLOSE_CALL_RATIO * ranked[1].gain else None

    why = (
        f"{_possessive(top)} raised Canada's chance of scoring more than any other action "
        "in the 20 seconds before the goal."
    )
    if runner_up:
        why += f" It was a close call with {_possessive(runner_up)}."
    return KeyMoment(top, runner_up, why)


def select_actions(actions: tuple[Action, ...], key: KeyMoment) -> list[Action]:
    """Choose at most 12 actions to export.

    Args:
        actions: All actions in the window, the goal last.
        key: The key moment. It and its runner-up are always kept.

    Returns:
        The last 12. If the key moment or runner-up is earlier, everything from
        there on, without the shortest carries.

    Raises:
        MomentError: More than 12 are left once the other carries are gone.
    """
    needed = [action for action in (key.action, key.runner_up) if action]
    first = min(actions.index(action) for action in needed)
    chosen = list(actions[min(first, max(len(actions) - MAX_ACTIONS, 0)) :])
    carries = [action for action in chosen if action.type == "carry" and action not in needed]
    carries.sort(key=lambda carry: (carry.end[0] - carry.start[0]) ** 2 + (carry.end[1] - carry.start[1]) ** 2)
    for carry in carries[: max(len(chosen) - MAX_ACTIONS, 0)]:
        chosen.remove(carry)
    if len(chosen) > MAX_ACTIONS:
        raise MomentError(f"{len(chosen)} actions are left after dropping carries. The contract allows {MAX_ACTIONS}")
    return chosen


def find_moments(match_ids: list[str], load=load_match) -> list[GoalMoment]:
    """Find the key moment of every Canada goal in some matches.

    Args:
        match_ids: Matches listed in MATCHES.
        load: Function that returns a RawMatch for a match ID. Tests pass one that reads fixtures.

    Returns:
        One entry per goal, in match order.
    """
    moments = []
    for match_id in match_ids:
        match = load(match_id)
        for goal in extract_goals(match):
            key = pick_key_moment(goal)
            moments.append(GoalMoment(goal, key, describe_off_ball(match, key.action, goal.actions[-1].event_id)))
    return moments


def _point_json(point: Point | None) -> dict | None:
    """A point as the contract writes it."""
    return {"x": point[0], "y": point[1]} if point else None


def _goal_json(moment: GoalMoment) -> dict:
    """One goal as #/$defs/goal."""
    goal, key, off_ball = moment.goal, moment.key, moment.off_ball
    actions = select_actions(goal.actions, key)
    return {
        "goal_id": goal.goal_id,
        "match_id": goal.match_id,
        "team": goal.team,
        "opponent": goal.opponent,
        "competition": goal.competition,
        "scorer": goal.scorer,
        "own_goal": goal.own_goal,
        "minute_label": f"{goal.minute}'",
        "start_type": goal.start_type,
        "seconds_in_possession": goal.seconds_in_possession,
        "evidence": "events_360" if off_ball.source == "360" else "events",
        "actions": [
            {
                "order": order,
                "type": action.type,
                "by_canada": action.by_canada,
                "player": action.player,
                "start": _point_json(action.start),
                "end": _point_json(action.end),
                "label": action.label,
            }
            for order, action in enumerate(actions, start=1)
        ],
        "key_moment": {
            "action_order": actions.index(key.action) + 1,
            "category": key.action.category,
            "why": key.why,
            "gain": key.action.gain,
            "close_call": key.runner_up is not None,
            "runner_up_order": actions.index(key.runner_up) + 1 if key.runner_up else None,
            "picked_by": "rule",
        },
        "off_ball": {
            "source": off_ball.source,
            "visible_players": off_ball.visible_players,
            "players": [asdict(player) for player in off_ball.players],
            "opponents_goal_side": off_ball.opponents_goal_side,
            "opponents_bypassed": off_ball.opponents_bypassed,
            "receiver_space": off_ball.receiver_space,
            "note": off_ball.note,
        },
        "source_url": goal.source_url,
    }


def build_output(moments: list[GoalMoment], run_id: str) -> dict:
    """Build moments.json and check it against the contract.

    Args:
        moments: All eight goals.
        run_id: Run that produced them.

    Returns:
        Content that follows #/$defs/moments.

    Raises:
        BuildError: The content breaks the contract.
    """
    content = {
        "metadata": {
            "contract_version": "1.0.0",
            "run_id": run_id,
            "matches": len({moment.goal.match_id for moment in moments}),
            "excluded": ["World Cup 2026 goals"],
            "reason": (
                "The 2026 tournaments have no public action-by-action data. "
                "The rule sees the ball, not the runs, so it can miss a key off-ball movement."
            ),
            "source": "StatsBomb open data",
        },
        "goals": [_goal_json(moment) for moment in moments],
    }
    definitions = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))["$defs"]
    try:
        jsonschema.validate(content, {"$ref": "#/$defs/moments", "$defs": definitions})
    except jsonschema.ValidationError as error:
        raise BuildError(f"{OUTPUT_NAME} breaks the contract: {error.message}") from error
    return content


def _write_csv(path: Path, rows: list[dict]) -> None:
    """Write rows with the first row's keys as the header."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    write_atomic(path, buffer.getvalue().encode())


def write_tables(moments: list[GoalMoment], moments_dir: Path) -> None:
    """Write the CSVs that dbt loads: goals, goal_actions and goal_moments.

    Args:
        moments: All goals.
        moments_dir: Folder for the CSVs.
    """
    goals, actions, picks = [], [], []
    for moment in moments:
        goal, key, off_ball = moment.goal, moment.key, moment.off_ball
        goals.append({name: value for name, value in vars(goal).items() if name != "actions"})
        for order, action in enumerate(goal.actions, start=1):
            end_x, end_y = action.end or (None, None)
            actions.append(
                {
                    "goal_id": goal.goal_id,
                    "action_order": order,
                    "event_id": action.event_id,
                    "type": action.type,
                    "category": action.category,
                    "by_canada": action.by_canada,
                    "player_name": action.player,
                    "seconds_before_goal": action.seconds_before_goal,
                    "start_x": action.start[0],
                    "start_y": action.start[1],
                    "end_x": end_x,
                    "end_y": end_y,
                    "gain": action.gain,
                    "label": action.label,
                }
            )
        picks.append(
            {
                "goal_id": goal.goal_id,
                "event_id": key.action.event_id,
                "player_name": key.action.player,
                "category": key.action.category,
                "gain": key.action.gain,
                "close_call": key.runner_up is not None,
                "runner_up_event_id": key.runner_up.event_id if key.runner_up else None,
                "why": key.why,
                "off_ball_source": off_ball.source,
                "visible_players": off_ball.visible_players,
                "opponents_goal_side": off_ball.opponents_goal_side,
                "opponents_bypassed": off_ball.opponents_bypassed,
                "receiver_space": off_ball.receiver_space,
            }
        )
    _write_csv(moments_dir / "goals.csv", goals)
    _write_csv(moments_dir / "goal_actions.csv", actions)
    _write_csv(moments_dir / "goal_moments.csv", picks)


def main() -> int:
    """Download, pick, build and test, then write moments.json and print the result.

    Returns:
        Exit code: 0 on success, 1 on failure.
    """
    paths = Paths()
    log = start_run(paths)
    started = time.monotonic()
    try:
        fetch_all(paths.raw_dir, log)
        try:
            moments = find_moments(list(MATCHES))
        except (MomentError, requests.RequestException) as error:
            log.log("moments.extract", "failed", duration_ms=elapsed_ms(started), reason=str(error))
            raise
        content = build_output(moments, log.run_id)
        write_tables(moments, paths.moments_dir)
        log.log("moments.extract", "ok", rows_out=len(moments), duration_ms=elapsed_ms(started))
        # dbt compares the key moments with control_values.json, so a wrong pick is never written.
        transform(paths, log)
    except (FetchError, BuildError, MomentError, requests.RequestException) as error:
        print(f"FAILED: {error}", file=sys.stderr)
        return 1
    write_json(paths.output_dir / OUTPUT_NAME, content)
    log.log("moments.write", "ok", rows_out=len(moments))

    print("Biggest swing before each goal:")
    for moment in moments:
        goal, off_ball = moment.goal, moment.off_ball
        print(f"  {goal.scorer} v {goal.opponent}, {goal.competition}, {goal.minute}': {moment.key.why}")
        print(f"    start {goal.start_type}, {goal.seconds_in_possession} s in possession, positions {off_ball.source}")
    starts = Counter(moment.goal.start_type for moment in moments)
    print(f"Began from a throw-in, corner or free kick: {sum(starts[kind] for kind in SET_STARTS)} of {len(moments)}")
    print("This is a small sample from three tournaments.")
    print(f"Run log: {log.path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
