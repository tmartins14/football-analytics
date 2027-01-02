"""export_visuals — writes the scorecard and the chart data from the facts table.

Every rank, median and label is computed here. If a rank or value differs from
contracts/control_values.json, the export stops and writes nothing.

Usage:
    python -m ai.canada_style.export_visuals    # run `make canada` first
"""

import json
import math
import sys
import time
from dataclasses import dataclass
from statistics import fmean, median

import jsonschema

from ai.canada_style import extract_shapes
from ai.canada_style.build import CONTROL_VALUES_PATH, SCHEMA_PATH, Paths, query, start_run, write_json
from ai.canada_style.extract_shapes import ShapeReading
from ai.canada_style.fetch import SOURCE_COMMIT, elapsed_ms
from ai.canada_style.fifa_pdf import SHAPE_BLOCKS, SHAPE_PARTS

SCORECARD_NAME = "scorecard.json"
RANK_STRIPS_NAME = "rank_strips.json"
BLOCK_SHAPES_NAME = "block_shapes.json"

EXCLUDED_MATCH = "2026-M027-CAN-QAT"
# The last words match the tournament name, so a chart can tell which set it applies to.
EXCLUDED_LABEL = "Canada v Qatar, 2026 World Cup"
EXCLUDED_REASON = "Qatar had two players sent off, so the match is left out for both teams."

HIGH_PRESS = "phase.out_of_possession.high_press"
COUNTER_PRESS = "phase.out_of_possession.counter_press"
TRANSITION = "phase.in_possession.attacking_transition"
COUNTER_ATTACK = "phase.in_possession.counter_attack"
GOALS = "key.goals"
PRESSURES = "derived.pressures_per_50_opponent_possession"
SHAPE_METRICS = ("shape.mid.length_m", "shape.mid.line_height_m")

MEN_CSV_URL = f"https://github.com/Alamyy/Worldcup26/tree/{SOURCE_COMMIT}/data/csv"
MEN_REPORTS_URL = "https://www.fifatrainingcentre.com/"
WOMEN_REPORTS_URL = (
    "https://www.fifatrainingcentre.com/en/game/tournaments/olympic-football-tournament/2024/"
    "post-match-summary-reports-women.php"
)

OUT_OF_POSSESSION = "% of time without the ball"
# metric_id, label, unit, principle: the rows of the rank strip, in order.
STRIP_ROWS = (
    (HIGH_PRESS, "High press", OUT_OF_POSSESSION, "press"),
    (COUNTER_PRESS, "Counter-press", OUT_OF_POSSESSION, "press"),
    (TRANSITION, "Attacking transition", "% of possession", "attack_quickly"),
    (COUNTER_ATTACK, "Counter-attack", "% of possession", "attack_quickly"),
    (GOALS, "Goals", "per match", "attack_quickly"),
)


class ExportError(RuntimeError):
    """A number differs from the control values, or an output breaks the contract."""


@dataclass(frozen=True)
class TeamSet:
    """A group of teams that are only ranked against each other."""

    key: str
    canada: str
    tournament: str
    size: int


@dataclass(frozen=True)
class Ranking:
    """Every team's average for one metric, and where Canada sits."""

    names: dict[str, str]
    values: dict[str, float]
    canada: str
    matches: int

    @property
    def value(self) -> float:
        """Canada's average."""
        return self.values[self.canada]

    @property
    def rank(self) -> int:
        """Canada's rank, highest value first. Ties share the better rank."""
        return 1 + sum(value > self.value for value in self.values.values())


MEN = TeamSet("men", "CAN", "2026 World Cup", 48)
WOMEN = TeamSet("women", "CAN-W", "Paris 2024", 12)
TEAM_SETS = (MEN, WOMEN)

Rankings = dict[tuple[str, str], Ranking]


def ordinal(number: int) -> str:
    """Write a rank in words, such as 1st or 23rd.

    Args:
        number: Rank, from 1.

    Returns:
        The number with its ending.
    """
    if number % 100 in (11, 12, 13):
        return f"{number}th"
    return f"{number}{({1: 'st', 2: 'nd', 3: 'rd'}).get(number % 10, 'th')}"


def whole(value: float) -> int:
    """Round half up, so 2.5 becomes 3.

    Args:
        value: A positive number.

    Returns:
        The nearest whole number.
    """
    return math.floor(value + 0.5)


def rank_teams(paths: Paths) -> Rankings:
    """Average each metric per team and rank Canada within its own set.

    Args:
        paths: Where the facts table is.

    Returns:
        A Ranking for each (team set, metric ID).

    Raises:
        ExportError: A set does not have the expected number of teams.
    """
    metric_ids = ", ".join(f"'{metric_id}'" for metric_id, *_ in STRIP_ROWS)
    rows = query(
        paths.database,
        f"""
        with facts as (
            select * from fct_team_match_metric where match_id != '{EXCLUDED_MATCH}'
        ),
        pressures as (
            select pressed.match_id, pressed.team_id, '{PRESSURES}' as metric_id,
                pressed.value / opponent.value * 50 as value
            from facts as pressed
            inner join facts as opponent
                on pressed.match_id = opponent.match_id and pressed.team_id != opponent.team_id
            where pressed.metric_id = 'pressure.total_pressures' and opponent.metric_id = 'key.possession'
        ),
        all_metrics as (
            select match_id, team_id, metric_id, value from facts where metric_id in ({metric_ids})
            union all
            select * from pressures
        )
        select team_set, metric_id, team_id, team_name, avg(value), count(value)
        from all_metrics inner join dim_team using (team_id)
        group by all
        order by team_set, metric_id, team_name
        """,
    )
    grouped: dict[tuple[str, str], list[tuple]] = {}
    for team_set, metric_id, *team in rows:
        grouped.setdefault((team_set, metric_id), []).append(tuple(team))

    rankings = {}
    for team_set in TEAM_SETS:
        for metric_id in (*(row[0] for row in STRIP_ROWS), PRESSURES):
            teams = grouped.get((team_set.key, metric_id), [])
            if len(teams) != team_set.size:
                raise ExportError(f"{metric_id}: {len(teams)} {team_set.key}'s teams, not {team_set.size}")
            rankings[team_set.key, metric_id] = Ranking(
                names={team_id: name for team_id, name, _, _ in teams},
                # Rounded so that equal averages compare as equal.
                values={team_id: round(value, 6) for team_id, _, value, _ in teams},
                canada=team_set.canada,
                matches=next(count for team_id, _, _, count in teams if team_id == team_set.canada),
            )
    return rankings


def check_ranks(rankings: Rankings, control: dict) -> None:
    """Compare Canada's numbers with the control values.

    Args:
        rankings: Result of rank_teams.
        control: Content of control_values.json.

    Raises:
        ExportError: A value or rank differs.
    """
    differences = []
    men = {row["metric_id"]: (row["value"], row["rank"]) for row in control["ranks"]}
    for metric_id in (*(row[0] for row in STRIP_ROWS), PRESSURES):
        found = rankings["men", metric_id]
        if (round(found.value, 2), found.rank) != men[metric_id]:
            differences.append(f"men {metric_id}: {found.value}, {ordinal(found.rank)}, not {men[metric_id]}")
    averages = control["paris_2024"]["canada_averages"]
    for metric_id, *_ in STRIP_ROWS:
        found = rankings["women", metric_id]
        expected = averages[metric_id.rsplit(".", 1)[-1]]
        if round(found.value, 2) != expected:
            differences.append(f"women {metric_id}: {found.value}, not {expected}")
    if differences:
        raise ExportError("numbers differ from the control values: " + "; ".join(differences))


def load_shapes(paths: Paths) -> dict[str, list[ShapeReading]]:
    """Collect the shape readings for the matches that count.

    Args:
        paths: Where the facts table is.

    Returns:
        Readings for men, from the committed CSV, and for women, from the facts table.
    """
    men = extract_shapes.load_readings(extract_shapes.READINGS_PATH)
    columns = ", ".join(f"max(value) filter (metric_id like '%.{part}')" for part in SHAPE_PARTS)
    women = query(
        paths.database,
        f"""
        select match_id, team_id, split_part(metric_id, '.', 2) as block, {columns}, max(source_page), max(source_url)
        from fct_team_match_metric inner join dim_match using (match_id)
        where metric_id like 'shape.%' and 'CAN-W' in (home_team_id, away_team_id)
        group by 1, 2, 3
        order by 1, 2, 3
        """,
    )
    return {
        "men": [reading for reading in men if reading.match_id != EXCLUDED_MATCH],
        "women": [ShapeReading(*row) for row in women],
    }


def shape_problems(readings: dict[str, list[ShapeReading]], control: dict) -> list[str]:
    """Run both checks on what the shape numbers mean.

    Args:
        readings: Result of load_shapes.
        control: Content of control_values.json.

    Returns:
        Why the shapes can't be used. Empty if they can.

    Raises:
        ExportError: Canada's numbers differ from the control values.
    """
    problems = [] if extract_shapes.EYE_CHECK_PASSED else ["The check by eye failed"]
    for team_set in TEAM_SETS:
        found = readings[team_set.key]
        if len({reading.match_id for reading in found}) != 4 or len(found) != 4 * 2 * len(SHAPE_BLOCKS):
            problems.append(f"The {team_set.key}'s shape readings are not complete")
        problems += [f"Line height does not fall for {line}" for line in extract_shapes.find_rule_breaks(found)]
    if problems:
        return problems

    shapes = {
        (reading.match_id, reading.team_id, reading.block): [getattr(reading, part) for part in SHAPE_PARTS]
        for reading in (*readings["men"], *readings["women"])
    }
    men, women = control["fifa_shapes"], control["paris_2024"]["matches"]
    expected = {
        (match_id, "CAN", block): men["canada"][block][index]
        for index, match_id in enumerate(men["match_order"])
        for block in SHAPE_BLOCKS
    } | {
        (match_id, team_id, block): numbers["shape"][block]
        for match_id, teams in women.items()
        for team_id, numbers in teams.items()
        for block in SHAPE_BLOCKS
    }
    differences = [f"{key}: {shapes.get(key)}, not {value}" for key, value in expected.items() if shapes.get(key) != value]
    if differences:
        raise ExportError("shapes differ from the control values: " + "; ".join(differences))
    return []


def average_shapes(readings: list[ShapeReading], team_set: TeamSet) -> dict:
    """Average Canada's shape and its opponents' for each block.

    Args:
        readings: Readings for one set.
        team_set: The set they belong to.

    Returns:
        One entry for the sets list of block_shapes.json.
    """

    def average(block: str, canada: bool) -> dict[str, float]:
        side = [item for item in readings if item.block == block and (item.team_id == team_set.canada) == canada]
        return {part: round(fmean(getattr(item, part) for item in side), 2) for part in SHAPE_PARTS}

    return {
        "team_set": team_set.key,
        "tournament": team_set.tournament,
        "matches": len({reading.match_id for reading in readings}),
        "blocks": [
            {"block": block, "canada": average(block, True), "opponents": average(block, False)}
            for block in SHAPE_BLOCKS
        ],
    }


def _verdict(headline: str, evidence: str, metric_ids: tuple[str, ...], source_url: str) -> dict:
    """Build a measured verdict."""
    return {
        "status": "measured",
        "headline": headline,
        "evidence": evidence,
        "metric_ids": list(metric_ids),
        "source_url": source_url,
    }


def _pending_shape() -> dict:
    """Build the verdict shown while the shape numbers can't be trusted."""
    return {
        "status": "pending",
        "headline": "Not measured yet",
        "evidence": "The shape readings have not passed both checks",
        "metric_ids": list(SHAPE_METRICS),
        "source_url": None,
    }


def _mid_block(shapes: dict) -> tuple[dict, dict]:
    """Return Canada's and the opponents' mid-block averages."""
    [mid] = [block for block in shapes["blocks"] if block["block"] == "mid"]
    return mid["canada"], mid["opponents"]


def men_verdicts(rankings: Rankings, shapes: dict | None) -> dict[str, dict]:
    """Fill the computed numbers into the men's text.

    Args:
        rankings: Result of rank_teams.
        shapes: The men's entry from average_shapes, or None if a shape check failed.

    Returns:
        A verdict for each principle.

    Raises:
        ExportError: The averages no longer support the fixed text on shape.
    """
    rank = {metric_id: ordinal(rankings["men", metric_id].rank) for metric_id in (HIGH_PRESS, PRESSURES, TRANSITION, GOALS)}
    compact = _pending_shape()
    if shapes:
        canada, opponents = _mid_block(shapes)
        higher = whole(canada["line_height_m"] - opponents["line_height_m"])
        if abs(canada["length_m"] - opponents["length_m"]) > 1 or higher < 1:
            raise ExportError(f"the men's text on shape is not supported: {canada} against {opponents}")
        compact = _verdict(
            "Likely, and higher up the pitch",
            f"As short as opponents in the mid block, with a line {higher} m higher",
            SHAPE_METRICS,
            MEN_REPORTS_URL,
        )
    return {
        "press": _verdict(
            "Yes, through timing rather than volume",
            f"{rank[HIGH_PRESS]} of 48 for time in a high press, "
            f"{rank[PRESSURES]} for pressures, adjusted for possession",
            (HIGH_PRESS, PRESSURES),
            MEN_CSV_URL,
        ),
        "attack_quickly": _verdict(
            "Half: the breaks came, the goals didn't",
            f"{rank[TRANSITION]} for time in attacking transition, {rank[GOALS]} for goals",
            (TRANSITION, GOALS),
            MEN_CSV_URL,
        ),
        "compact": compact,
    }


def women_verdicts(rankings: Rankings, shapes: dict | None) -> dict[str, dict]:
    """Choose the women's text from their ranks out of 12.

    Args:
        rankings: Result of rank_teams.
        shapes: The women's entry from average_shapes, or None if a shape check failed.

    Returns:
        A verdict for each principle.
    """
    rank = {metric_id: rankings["women", metric_id].rank for metric_id, *_ in STRIP_ROWS}
    if rank[HIGH_PRESS] <= 4:
        press = "Yes, they pressed high"
    elif rank[HIGH_PRESS] <= 8:
        press = "In between"
    else:
        press = "Not often"

    if rank[TRANSITION] > 4:
        attack = "Not clearly"
    elif rank[GOALS] <= 4:
        attack = "Yes, and it paid off"
    else:
        attack = "Half: the breaks came, the goals didn't"

    compact = _pending_shape()
    if shapes:
        canada, opponents = (shape["length_m"] for shape in _mid_block(shapes))
        compact = _verdict(
            "Yes, as compact as opponents" if canada - opponents <= 1 else "Looser than opponents",
            f"{whole(canada)} m long in the mid block, opponents {whole(opponents)} m",
            SHAPE_METRICS[:1],
            WOMEN_REPORTS_URL,
        )
    return {
        "press": _verdict(
            press,
            f"{ordinal(rank[HIGH_PRESS])} of 12 for time in a high press, {ordinal(rank[COUNTER_PRESS])} for counter-press",
            (HIGH_PRESS, COUNTER_PRESS),
            WOMEN_REPORTS_URL,
        ),
        "attack_quickly": _verdict(
            attack,
            f"{ordinal(rank[TRANSITION])} of 12 for time in attacking transition, {ordinal(rank[GOALS])} for goals",
            (TRANSITION, GOALS),
            WOMEN_REPORTS_URL,
        ),
        "compact": compact,
    }


def build_metadata(run_id: str, reason: str, source: str) -> dict:
    """Build the metadata block. matches counts Canada's matches in both sets."""
    return {
        "contract_version": "1.0.0",
        "run_id": run_id,
        "matches": 8,
        "excluded": [EXCLUDED_LABEL],
        "reason": reason,
        "source": source,
    }


def build_scorecard(rankings: Rankings, shapes: dict[str, dict] | None, run_id: str) -> dict:
    """Build scorecard.json.

    Args:
        rankings: Result of rank_teams.
        shapes: Averages by set, or None if a shape check failed.
        run_id: ID of this run.

    Returns:
        Content that follows #/$defs/scorecard.
    """
    men = men_verdicts(rankings, shapes and shapes["men"])
    women = women_verdicts(rankings, shapes and shapes["women"])
    labels = {"press": "Press", "attack_quickly": "Attack quickly", "compact": "Stay compact"}
    return {
        "rows": [
            {"principle": principle, "label": label, "men": men[principle], "women": women[principle]}
            for principle, label in labels.items()
        ],
        "metadata": build_metadata(
            run_id,
            EXCLUDED_REASON,
            "FIFA Training Centre via Worldcup26 (CC BY 4.0), and FIFA's match reports",
        ),
    }


def build_rank_strips(rankings: Rankings, run_id: str) -> dict:
    """Build rank_strips.json.

    Args:
        rankings: Result of rank_teams.
        run_id: ID of this run.

    Returns:
        Content that follows #/$defs/rank_strips.
    """
    rows = []
    for team_set in TEAM_SETS:
        for metric_id, label, unit, principle in STRIP_ROWS:
            ranking = rankings[team_set.key, metric_id]
            rows.append(
                {
                    "team_set": team_set.key,
                    "tournament": team_set.tournament,
                    "matches": ranking.matches,
                    "metric_id": metric_id,
                    "label": label,
                    "unit": unit,
                    "principle": principle,
                    "median": round(median(ranking.values.values()), 2),
                    "highlight": {
                        "team_id": team_set.canada,
                        "value": round(ranking.value, 2),
                        "rank": ranking.rank,
                        "of": team_set.size,
                    },
                    "teams": [
                        {"team_id": team_id, "name": ranking.names[team_id], "value": round(value, 2)}
                        for team_id, value in ranking.values.items()
                    ],
                }
            )
    return {
        "rows": rows,
        "metadata": build_metadata(
            run_id,
            EXCLUDED_REASON,
            "FIFA Training Centre via Worldcup26 (CC BY 4.0), and FIFA's match reports",
        ),
    }


def build_block_shapes(shapes: dict[str, dict], run_id: str) -> dict:
    """Build block_shapes.json.

    Args:
        shapes: Averages by set.
        run_id: ID of this run.

    Returns:
        Content that follows #/$defs/block_shapes.
    """
    return {
        "sets": [shapes[team_set.key] for team_set in TEAM_SETS],
        "metadata": build_metadata(run_id, EXCLUDED_REASON, "FIFA Training Centre post-match summary reports"),
    }


def validate(content: dict, definition: str) -> None:
    """Check an output against the contract.

    Args:
        content: Output to check.
        definition: Name under $defs in the schema.

    Raises:
        ExportError: The output breaks the contract.
    """
    definitions = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))["$defs"]
    try:
        jsonschema.validate(content, {"$ref": f"#/$defs/{definition}", "$defs": definitions})
    except jsonschema.ValidationError as error:
        raise ExportError(f"{definition} breaks the contract: {error.message}") from error


def export(paths: Paths, run_id: str) -> tuple[dict[str, dict], list[str]]:
    """Build and check every output, then write them.

    Args:
        paths: Where the run reads and writes.
        run_id: ID of this run.

    Returns:
        Content by file name, and why block_shapes.json was left out, if it was.

    Raises:
        ExportError: A number or an output is wrong. Nothing is written.
    """
    control = json.loads(CONTROL_VALUES_PATH.read_text(encoding="utf-8"))
    rankings = rank_teams(paths)
    check_ranks(rankings, control)
    readings = load_shapes(paths)
    problems = shape_problems(readings, control)
    shapes = None if problems else {item.key: average_shapes(readings[item.key], item) for item in TEAM_SETS}

    outputs = {
        SCORECARD_NAME: build_scorecard(rankings, shapes, run_id),
        RANK_STRIPS_NAME: build_rank_strips(rankings, run_id),
    }
    if shapes:
        outputs[BLOCK_SHAPES_NAME] = build_block_shapes(shapes, run_id)
    for name, content in outputs.items():
        validate(content, name.removesuffix(".json"))

    for name, content in outputs.items():
        write_json(paths.output_dir / name, content)
    if not shapes:
        # An older file would keep a chart on the page that its checks no longer support.
        (paths.output_dir / BLOCK_SHAPES_NAME).unlink(missing_ok=True)
    return outputs, problems


def main() -> int:
    """Export the real data and print the scorecard.

    Returns:
        Exit code: 0 on success, 1 on failure.
    """
    paths = Paths()
    if not paths.database.exists():
        print("FAILED: no facts table yet. Run `make canada` first.", file=sys.stderr)
        return 1
    log = start_run(paths)
    started = time.monotonic()
    try:
        outputs, problems = export(paths, log.run_id)
    except ExportError as error:
        log.log("export_visuals", "failed", duration_ms=elapsed_ms(started), reason=str(error))
        print(f"FAILED: {error}", file=sys.stderr)
        return 1
    log.log(
        "export_visuals", "ok", rows_out=len(outputs), duration_ms=elapsed_ms(started), reason="; ".join(problems) or None
    )

    for row in outputs[SCORECARD_NAME]["rows"]:
        for team_set in TEAM_SETS:
            verdict = row[team_set.key]
            print(f"{row['label']:<15} {team_set.key:<6} {verdict['headline']} ({verdict['evidence']})")
    for row in outputs[RANK_STRIPS_NAME]["rows"]:
        canada = row["highlight"]
        print(
            f"{row['team_set']:<6} {row['label']:<21} {canada['value']:>6} "
            f"{ordinal(canada['rank'])} of {canada['of']}, median {row['median']}"
        )
    for problem in problems:
        print(f"No {BLOCK_SHAPES_NAME}: {problem}")
    print("Wrote " + ", ".join(outputs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
