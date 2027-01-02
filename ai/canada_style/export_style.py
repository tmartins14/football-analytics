"""export_style — writes style_detail.json: width with the ball, and how Canada presses.

Every average, rank and sentence is computed here. If a number differs from
contracts/control_values.json, the export stops and writes nothing.

Usage:
    python -m ai.canada_style.export_style    # run `make canada` and extract_style first
"""

import json
import sys
import time
from dataclasses import dataclass
from statistics import fmean, median

from ai.canada_style import extract_style
from ai.canada_style import export_visuals as visuals
from ai.canada_style.build import CONTROL_VALUES_PATH, Paths, query, start_run, write_json
from ai.canada_style.export_visuals import (
    COUNTER_PRESS,
    EXCLUDED_MATCH,
    EXCLUDED_REASON,
    TEAM_SETS,
    ExportError,
    TeamSet,
    ordinal,
)
from ai.canada_style.fetch import elapsed_ms
from ai.canada_style.fifa_pdf import SHAPE_PHASES

STYLE_DETAIL_NAME = "style_detail.json"

INSIDE = "pressure.pressing_direction_inside"
OUTSIDE = "pressure.pressing_direction_outside"
DIRECT = "pressure.direct_pressures"
TOTAL = "pressure.total_pressures"
DURATION = "pressure.avg_pressure_duration_s"
RECOVERY = "pressure.ball_recovery_time_s"
POSSESSION = "key.possession"
COMPLETED_LINE_BREAKS = "key.completed_line_breaks"
FINAL_THIRD_RECEPTIONS = "key.receptions_in_the_final_third"
# Computed here only. They are not in the facts table, so they don't change Ask the Match.
LINE_BREAKS_PER_50 = "derived.line_breaks_per_50_possession"
RECEPTIONS_PER_50 = "derived.final_third_receptions_per_50_possession"
PRESSED_OUTSIDE = "derived.pressed_outside_pct"
DIRECT_SHARE = "derived.direct_share_pct"

SOURCE_METRICS = (
    INSIDE,
    OUTSIDE,
    DIRECT,
    TOTAL,
    DURATION,
    RECOVERY,
    POSSESSION,
    COMPLETED_LINE_BREAKS,
    FINAL_THIRD_RECEPTIONS,
    COUNTER_PRESS,
)
# Metric ID to its name in control_values.json.
CONTROL_NAMES = {
    LINE_BREAKS_PER_50: "line_breaks_per_50",
    RECEPTIONS_PER_50: "final_third_receptions_per_50",
    RECOVERY: "ball_recovery_time_s",
    PRESSED_OUTSIDE: "pressed_outside_pct",
    DIRECT_SHARE: "direct_share_pct",
    DURATION: "pressure_duration_s",
}
LOWEST_FIRST = (RECOVERY,)

# metric_id, label, unit: the three rows on how Canada presses. FIFA defines "shown outside"
# as a deliberate attempt to force the player with the ball away from the centre of the pitch:
# https://www.fifatrainingcentre.com/en/resources-tools/football-language/out-of-possession/defensive-pressure/pressing/pressing-direction/index.php
STRIP_ROWS = (
    (PRESSED_OUTSIDE, "Pressed outside, away from the centre", "% of presses shown inside or outside"),
    (DIRECT_SHARE, "Direct pressure", "% of all pressures"),
    (DURATION, "Pressure duration", "seconds on average"),
)

# Phase to its chart label and its name in a sentence. The phases are FIFA's.
PHASE_LABELS = {
    "build_up_low": ("Low build-up, with the ball", "low build-up"),
    "build_up_mid": ("Mid build-up, with the ball", "mid build-up"),
    "final_third": ("Final third, with the ball", "the final third"),
}
# Stage 3 uses the same limit for the length of the mid block.
SAME_WIDTH_M = 1

DEFINITION = {
    "text": (
        "With the ball, Canada spreads only as wide as it needs to move forward and hurt the opponent. "
        "Otherwise players stay close together, so they can win the ball back quickly if they lose it."
    ),
    "source_url": (
        "https://www.tsn.ca/soccer/article/"
        "fast-aggressive-and-united-inside-canada-soccers-plan-to-create-a-national-style/"
    ),
    "note": (
        "The principle is Kenneth Heiner-Møller's, as reported by TSN. He gives no width in metres. "
        "The three tests are ours, not Canada Soccer's. They can't show that a width was right, or that it "
        "caused anything. The women's numbers are from Paris 2024, before Casey Stoney became head coach."
    ),
}


@dataclass(frozen=True)
class Measure:
    """Every team's number for one measure, and where Canada sits."""

    names: dict[str, str]
    values: dict[str, float]
    canada: str
    lowest_first: bool = False

    @property
    def value(self) -> float:
        """Canada's number."""
        return self.values[self.canada]

    @property
    def rank(self) -> int:
        """Canada's rank. Ties share the better rank."""
        if self.lowest_first:
            return 1 + sum(value < self.value for value in self.values.values())
        return 1 + sum(value > self.value for value in self.values.values())

    @property
    def third(self) -> str:
        """The third of the teams that Canada's rank falls in."""
        return ("top", "middle", "bottom")[(self.rank - 1) * 3 // len(self.values)]


Measures = dict[tuple[str, str], Measure]
# Team to match to metric ID to value.
Facts = dict[str, dict[str, dict[str, float]]]


def load_facts(paths: Paths, pressing_rows: list[dict]) -> tuple[Facts, dict[str, dict[str, str]]]:
    """Collect the numbers the measures need, without the Qatar match.

    Args:
        paths: Where the facts table is.
        pressing_rows: Rows of pressing_paris.csv.

    Returns:
        The numbers of each team's matches, and each set's team names by team_id.
    """
    facts: Facts = {}
    names: dict[str, dict[str, str]] = {}
    # Every match a team played starts empty, so a number that is missing later is noticed.
    for team_set, team_id, team_name, match_id in query(
        paths.database,
        f"""
        select team_set, team_id, team_name, match_id
        from dim_match inner join dim_team on team_id in (home_team_id, away_team_id)
        where match_id != '{EXCLUDED_MATCH}'
        order by team_set, team_name, match_id
        """,
    ):
        names.setdefault(team_set, {})[team_id] = team_name
        facts.setdefault(team_id, {})[match_id] = {}

    metric_ids = ", ".join(f"'{metric_id}'" for metric_id in SOURCE_METRICS)
    rows = query(
        paths.database,
        f"""
        select match_id, team_id, metric_id, value
        from fct_team_match_metric
        where metric_id in ({metric_ids}) and match_id != '{EXCLUDED_MATCH}'
        """,
    )
    rows += [
        (row["match_id"], row["team_id"], row["metric_id"], float(row["value"])) for row in pressing_rows if row["value"]
    ]
    for match_id, team_id, metric_id, value in rows:
        facts[team_id][match_id][metric_id] = value
    return facts, names


def measure_team(matches: list[dict[str, float]]) -> dict[str, float]:
    """Work out every measure for one team.

    Args:
        matches: Metric ID to value, for each of the team's matches.

    Returns:
        Measure to value, rounded so that equal numbers compare as equal.

    Raises:
        KeyError: A match has no value for a metric.
    """

    def average(metric_id: str) -> float:
        return fmean(match[metric_id] for match in matches)

    def per_50(metric_id: str) -> float:
        return fmean(match[metric_id] / match[POSSESSION] * 50 for match in matches)

    def total(*metric_ids: str) -> float:
        return sum(match[metric_id] for match in matches for metric_id in metric_ids)

    measures = {
        LINE_BREAKS_PER_50: per_50(COMPLETED_LINE_BREAKS),
        RECEPTIONS_PER_50: per_50(FINAL_THIRD_RECEPTIONS),
        RECOVERY: average(RECOVERY),
        COUNTER_PRESS: average(COUNTER_PRESS),
        PRESSED_OUTSIDE: total(OUTSIDE) / total(INSIDE, OUTSIDE) * 100,
        DIRECT_SHARE: total(DIRECT) / total(TOTAL) * 100,
        DURATION: average(DURATION),
    }
    return {metric_id: round(value, 6) for metric_id, value in measures.items()}


def rank_measures(facts: Facts, names: dict[str, dict[str, str]]) -> Measures:
    """Work out every measure for every team, each set on its own.

    Args:
        facts: Numbers from load_facts.
        names: Team names from load_facts.

    Returns:
        A Measure for each (team set, metric ID).

    Raises:
        ExportError: A team or a number is missing, so a rank would be wrong.
    """
    measures: Measures = {}
    for team_set in TEAM_SETS:
        teams = names.get(team_set.key, {})
        if len(teams) != team_set.size:
            raise ExportError(f"{len(teams)} {team_set.key}'s teams, not {team_set.size}")
        by_team = {}
        for team_id in teams:
            try:
                by_team[team_id] = measure_team(list(facts[team_id].values()))
            except KeyError as error:
                raise ExportError(f"{error.args[0]} was not read for {team_id} in every match, so it has no rank") from error
        for metric_id in (*CONTROL_NAMES, COUNTER_PRESS):
            measures[team_set.key, metric_id] = Measure(
                names=teams,
                values={team_id: values[metric_id] for team_id, values in by_team.items()},
                canada=team_set.canada,
                lowest_first=metric_id in LOWEST_FIRST,
            )
    return measures


def compare_width(canada_m: float, opponents_m: float) -> str:
    """Put a difference in width into words.

    Args:
        canada_m: Canada's average width.
        opponents_m: The opponents' average width in the same matches.

    Returns:
        "narrower", "about the same" or "wider".
    """
    difference = round(canada_m - opponents_m, 6)
    if difference <= -SAME_WIDTH_M:
        return "narrower"
    return "about the same" if difference <= SAME_WIDTH_M else "wider"


def average_width(rows: list[dict], team_set: TeamSet) -> dict:
    """Average Canada's width with the ball and its opponents' for each phase.

    Args:
        rows: Rows of width.csv.
        team_set: The set to average.

    Returns:
        One entry for the width list of style_detail.json.
    """
    played = {row["match_id"] for row in rows if row["team_id"] == team_set.canada} - {EXCLUDED_MATCH}
    phases = []
    for phase in SHAPE_PHASES:
        widths: dict[bool, list[float]] = {True: [], False: []}
        for row in rows:
            if row["match_id"] in played and row["phase"] == phase:
                widths[row["team_id"] == team_set.canada].append(float(row["width_m"]))
        canada, opponents = round(fmean(widths[True]), 2), round(fmean(widths[False]), 2)
        phases.append(
            {
                "phase": phase,
                "label": PHASE_LABELS[phase][0],
                "canada_m": canada,
                "opponents_m": opponents,
                "comparison": compare_width(canada, opponents),
            }
        )
    return {"team_set": team_set.key, "tournament": team_set.tournament, "matches": len(played), "phases": phases}


def check_control(widths: dict[str, dict], measures: Measures, control: dict) -> None:
    """Compare Canada's numbers with the control values.

    Args:
        widths: Result of average_width, by team set.
        measures: Result of rank_measures.
        control: The style_detail part of control_values.json.

    Raises:
        ExportError: A width, value or rank differs.
    """
    differences = []
    for team_set in TEAM_SETS:
        for phase in widths[team_set.key]["phases"]:
            expected = control["width_m"][team_set.key][phase["phase"]]
            found = {"canada": phase["canada_m"], "opponents": phase["opponents_m"]}
            if found != expected:
                differences.append(f"{team_set.key} {phase['phase']}: {found}, not {expected}")
        for metric_id, name in CONTROL_NAMES.items():
            measure = measures[team_set.key, metric_id]
            expected = control["measures"][team_set.key][name]
            found = {"value": round(measure.value, 2), "rank": measure.rank}
            if found != expected:
                differences.append(f"{team_set.key} {name}: {found}, not {expected}")
    if differences:
        raise ExportError("numbers differ from the control values: " + "; ".join(differences))


def build_tests(team_set: TeamSet, width: dict, measures: Measures) -> list[dict]:
    """Write one sentence for each of the three width tests.

    Args:
        team_set: The set to write about.
        width: Its entry from average_width.
        measures: Result of rank_measures.

    Returns:
        Three entries for the tests list of style_detail.json.
    """
    where = {"men": "At the 2026 World Cup, without the Qatar match,", "women": "At Paris 2024,"}[team_set.key]
    canada = f"Canada's {team_set.key}"

    def place(metric_id: str) -> str:
        measure = measures[team_set.key, metric_id]
        return f"{ordinal(measure.rank)} of {team_set.size}, in the {measure.third} third"

    def value(metric_id: str) -> str:
        return f"{round(measures[team_set.key, metric_id].value, 2):g}"

    words = {"narrower": ("narrower", "than"), "about the same": ("about the same width", "as"), "wider": ("wider", "than")}
    comparisons = []
    for phase in width["phases"]:
        adjective, link = words[phase["comparison"]]
        # Only the first comparison names the opponents.
        against = "" if comparisons else f" {link} their opponents"
        comparisons.append(
            f"{adjective}{against} in {PHASE_LABELS[phase['phase']][1]} "
            f"({phase['canada_m']:g} m against {phase['opponents_m']:g} m)"
        )
    sentences = {
        "narrow": (
            f"{where} {canada} with the ball were {comparisons[0]}, {comparisons[1]} and {comparisons[2]}.",
            [f"shape_in_possession.{phase}.width_m" for phase in SHAPE_PHASES],
        ),
        "enough": (
            f"{where} {canada}, adjusted to 50% possession, averaged {value(LINE_BREAKS_PER_50)} completed line "
            f"breaks a match ({place(LINE_BREAKS_PER_50)}) and {value(RECEPTIONS_PER_50)} receptions in the "
            f"final third ({place(RECEPTIONS_PER_50)}).",
            [LINE_BREAKS_PER_50, RECEPTIONS_PER_50],
        ),
        "payoff": (
            f"{where} {canada} took {value(RECOVERY)} seconds on average to win the ball back "
            f"({place(RECOVERY)}, where 1st is the shortest), and spent {value(COUNTER_PRESS)}% of their time "
            f"without the ball in a counter-press ({place(COUNTER_PRESS)}).",
            [RECOVERY, COUNTER_PRESS],
        ),
    }
    return [
        {"team_set": team_set.key, "test": test, "sentence": sentence, "metric_ids": metric_ids}
        for test, (sentence, metric_ids) in sentences.items()
    ]


def build_rank_strips(team_set: TeamSet, matches: int, measures: Measures) -> list[dict]:
    """Build the three rows on how Canada presses.

    Args:
        team_set: The set to rank.
        matches: Canada's number of matches.
        measures: Result of rank_measures.

    Returns:
        Rows in the shape that rank_strips.json uses.
    """
    rows = []
    for metric_id, label, unit in STRIP_ROWS:
        measure = measures[team_set.key, metric_id]
        rows.append(
            {
                "team_set": team_set.key,
                "tournament": team_set.tournament,
                "matches": matches,
                "metric_id": metric_id,
                "label": label,
                "unit": unit,
                "principle": "press",
                "median": round(median(measure.values.values()), 2),
                "highlight": {
                    "team_id": team_set.canada,
                    "value": round(measure.value, 2),
                    "rank": measure.rank,
                    "of": team_set.size,
                },
                "teams": [
                    {"team_id": team_id, "name": measure.names[team_id], "value": round(value, 2)}
                    for team_id, value in measure.values.items()
                ],
            }
        )
    return rows


def export(paths: Paths, run_id: str) -> dict:
    """Build and check style_detail.json, then write it.

    Args:
        paths: Where the run reads and writes.
        run_id: ID of this run.

    Returns:
        What was written.

    Raises:
        ExportError: A check failed, or a number or the output is wrong. Nothing is written. If the
            meaning of the width numbers is in doubt, an older file is removed too: the contract
            needs at least one width set, so the file can't be written without one.
    """
    width_rows = extract_style.load_rows(extract_style.WIDTH_PATH)
    problems = [] if extract_style.EYE_CHECK_PASSED else ["the check by eye failed"]
    problems += [f"line height does not rise for {line}" for line in extract_style.find_rule_breaks(width_rows)]
    if problems:
        (paths.output_dir / STYLE_DETAIL_NAME).unlink(missing_ok=True)
        raise ExportError("the width numbers can't be used: " + "; ".join(problems))

    measures = rank_measures(*load_facts(paths, extract_style.load_rows(extract_style.PRESSING_PATH)))
    widths = {team_set.key: average_width(width_rows, team_set) for team_set in TEAM_SETS}
    check_control(widths, measures, json.loads(CONTROL_VALUES_PATH.read_text(encoding="utf-8"))["style_detail"])
    content = {
        "definition": DEFINITION,
        "width": list(widths.values()),
        "tests": [test for item in TEAM_SETS for test in build_tests(item, widths[item.key], measures)],
        "rank_strips": [
            row for item in TEAM_SETS for row in build_rank_strips(item, widths[item.key]["matches"], measures)
        ],
        "metadata": visuals.build_metadata(
            run_id,
            EXCLUDED_REASON,
            "FIFA Training Centre's match reports, partly via Worldcup26 (CC BY 4.0)",
        ),
    }
    visuals.validate(content, "style_detail")
    write_json(paths.output_dir / STYLE_DETAIL_NAME, content)
    return content


def main() -> int:
    """Export the real data and print it.

    Returns:
        Exit code: 0 on success, 1 on failure.
    """
    paths = Paths()
    for needed, command in ((paths.database, "make canada"), (extract_style.WIDTH_PATH, "extract_style")):
        if not needed.exists():
            print(f"FAILED: {needed.name} is missing. Run {command} first.", file=sys.stderr)
            return 1
    log = start_run(paths)
    started = time.monotonic()
    try:
        content = export(paths, log.run_id)
    except ExportError as error:
        log.log("export_style", "failed", duration_ms=elapsed_ms(started), reason=str(error))
        print(f"FAILED: {error}", file=sys.stderr)
        return 1
    log.log("export_style", "ok", rows_out=1, duration_ms=elapsed_ms(started))

    for test in content["tests"]:
        print(f"{test['team_set']:<6} {test['test']:<7} {test['sentence']}")
    for row in content["rank_strips"]:
        canada = row["highlight"]
        print(
            f"{row['team_set']:<6} {row['label']}: {canada['value']} "
            f"{ordinal(canada['rank'])} of {canada['of']}, median {row['median']}"
        )
    print(f"Wrote {STYLE_DETAIL_NAME}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
