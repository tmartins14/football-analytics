"""tools — the fixed list of lookups a question can use. Python runs them, never the model.

Numbers come from the facts table and the goals table. Text comes from the library.
Every result has an ID that a claim can cite, and carries the only sentences a claim may
use about it. Python writes the ones about facts and goals. The ones about passages stand
in the library. So no model ever writes a claim.
"""

import json
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import fmean

import duckdb

from ai.canada_style.ask.index import Library, Passage
from ai.canada_style.build import Paths
from ai.canada_style.export_visuals import (
    BLOCK_SHAPES_NAME,
    EXCLUDED_LABEL,
    EXCLUDED_MATCH,
    EXCLUDED_REASON,
    MEN,
    MEN_CSV_URL,
    PRESSURES,
    SHAPE_METRICS,
    STRIP_ROWS,
    WOMEN,
    WOMEN_REPORTS_URL,
    TeamSet,
    load_shapes,
    ordinal,
    rank_teams,
)

TEAM_SETS = {"men": MEN, "women": WOMEN}
TOOL_NAMES = ("search_passages", "get_metric", "rank_metric", "get_goal", "list_gaps")
# The metrics stage 3 reports for each principle, so a plan does not have to guess them from their names.
PRINCIPLE_METRICS = {
    principle: [metric_id for metric_id, _, _, belongs_to in STRIP_ROWS if belongs_to == principle]
    for principle in ("press", "attack_quickly")
} | {"compact": list(SHAPE_METRICS)}
SET_PIECES = ("throw_in", "corner", "free_kick")
# "Canada v Qatar", and the opponent in it.
EXCLUDED_NAME = EXCLUDED_LABEL.split(",")[0]
EXCLUDED_OPPONENT = next(name for name in EXCLUDED_NAME.split(" v ") if name != "Canada")
LEFT_OUT = f"Already left out of every average, every rank and \"each\". {EXCLUDED_REASON}"
PARIS_NOTE = "These numbers are from Paris 2024, before Casey Stoney, who started in 2025."
# Articles from this date on describe the women's 2026 team when they write about the women.
WOMEN_2026 = "2026-01-01"
ABOUT_WOMEN = re.compile(r"\b(?:women|woman|girls|(?:can)?wnt|stoney)\b", re.IGNORECASE)


# What each metric says Canada did. {v} is the number with its unit, {per} is where "a match" goes in an average, and
# {s} is the ending for any number but 1.
_SPENT = {
    "spent {v} of their time without the ball in": {
        "phase.out_of_possession.high_press": "a high press",
        "phase.out_of_possession.mid_press": "a mid-press",
        "phase.out_of_possession.low_press": "a low press",
        "phase.out_of_possession.high_block": "a high block",
        "phase.out_of_possession.mid_block": "a mid-block",
        "phase.out_of_possession.low_block": "a low block",
        "phase.out_of_possession.counter_press": "a counter-press",
        "phase.out_of_possession.defensive_transition": "defensive transition",
        "phase.out_of_possession.recovery": "recovery",
    },
    "spent {v} of their possession in": {
        "phase.in_possession.attacking_transition": "attacking transition",
        "phase.in_possession.build_up_opposed": "opposed build-up",
        "phase.in_possession.build_up_unopposed": "unopposed build-up",
        "phase.in_possession.counter_attack": "counter-attacks",
        "phase.in_possession.final_third": "the final third",
        "phase.in_possession.long_ball": "the long-ball phase",
        "phase.in_possession.progression": "the progression phase",
        "phase.in_possession.set_piece": "set pieces",
    },
}
_COUNTED = {
    "key.ball_progressions": "ball progression{s}",
    "key.completed_line_breaks": "completed line break{s}",
    "key.crosses": "cross{es}",
    "key.defensive_line_breaks": "defensive line break{s}",
    "key.forced_turnovers": "forced turnover{s}",
    "key.goals": "goal{s}",
    "key.receptions_in_the_final_third": "reception{s}{per} in the final third",
    "key.second_balls": "second ball{s}",
    "key.xg_expected_goals": "expected goals (xG)",
    "pressure.direct_pressures": "direct pressure{s}",
    "pressure.forced_turnovers": "forced turnover{s}",
    "pressure.pressing_direction_inside": "pressure{s}{per} towards the inside",
    "pressure.pressing_direction_outside": "pressure{s}{per} towards the outside",
    "pressure.pushing_on": "pushing-on action{s}",
    "pressure.pushing_on_into_pressing": "action{s}{per} of pushing on into pressing",
    "pressure.total_pressures": "pressure{s}",
    "set_play.corners_delivery_style.driven": "driven corner{s}",
    "set_play.corners_delivery_style.inswing": "inswinging corner{s}",
    "set_play.corners_delivery_style.lofted": "lofted corner{s}",
    "set_play.corners_delivery_style.outswing": "outswinging corner{s}",
    "set_play.corners_delivery_type.direct_to_area": "corner{s}{per} sent straight into the area",
    "set_play.corners_delivery_type.edge_of_penalty_area": "corner{s}{per} sent to the edge of the penalty area",
    "set_play.corners_delivery_type.short": "short corner{s}",
    "set_play.free_kicks.direct": "direct free kick{s}",
    "set_play.free_kicks.direct_off_target": "direct free kick{s}{per} off target",
    "set_play.free_kicks.direct_on_target": "direct free kick{s}{per} on target",
    "set_play.free_kicks.indirect": "indirect free kick{s}",
    "set_play.summary.total_corners": "corner{s}",
    "set_play.summary.total_free_kicks": "free kick{s}",
    "set_play.summary.total_penalties": "penalt{ies|y}",
    "set_play.summary.total_set_plays": "set play{s}",
    "set_play.summary.total_throw_ins": "throw-in{s}",
}
METRIC_WORDS = (
    {metric_id: f"{start} {phase}" for start, phases in _SPENT.items() for metric_id, phase in phases.items()}
    | {metric_id: f"had {{v}} {noun if '{per}' in noun else noun + '{per}'}" for metric_id, noun in _COUNTED.items()}
    | {
        f"shape.{block}.{part}": f"had a {name} {{v}} {words}"
        for block, name in (("high", "high block"), ("mid", "mid-block"), ("low", "low block"))
        for part, words in (
            ("length_m", "long from back to front"),
            ("width_m", "wide"),
            ("line_height_m", "from their own goal line, measured at its last line"),
        )
    }
    | {
        PRESSURES: "had {v} pressures, scaled to an even share of the ball,",
        "key.pass_completion": "completed {v} of their passes",
        "key.possession": "had {v} of possession",
        "key.total_distance_covered": "covered {v}{per}",
        "key.zone_4_low_speed_sprinting_20_25_km_h": "covered {v} in low-speed sprints{per}",
        "pressure.avg_pressure_duration_s": "kept up each pressure for {v}",
        "pressure.ball_recovery_time_s": "took {v} to recover the ball",
    }
)
_START_WORDS = {"throw_in": "a throw-in", "corner": "a corner", "free_kick": "a free kick", "goalkeeper": "the goalkeeper"}


class ToolError(ValueError):
    """The plan asked for something a tool can't look up."""


@dataclass(frozen=True)
class Reading:
    """One number that a claim may state.

    `kind` is value, count, rank, teams, matches or minute.
    """

    kind: str
    value: float
    unit: str = ""


@dataclass(frozen=True)
class Evidence:
    """One result with an ID. `kind` is fact, goal or passage, as in the contract's receipts."""

    kind: str
    id: str
    label: str
    url: str
    text: str
    readings: tuple[Reading, ...] = ()
    team_set: str | None = None
    metric_id: str | None = None
    # Canada's number against the others its text names: "highest", "lowest", "above", "below".
    # Python picks the sentences from it. An average is held against the opponents' average, and a rank against the other teams. For one
    # match, above and below are against the opponent, and highest and lowest are among Canada's matches.
    standing: frozenset[str] = frozenset()
    # Canada's opponent, for a fact about one match.
    opponent: str | None = None
    # An article that describes the women's 2026 team.
    reported: bool = False
    # An article from 2026 on about both teams. A claim about the women that cites it needs "reported" too.
    covers_women: bool = False
    # Every sentence a claim may use about this evidence, by the name a draft picks it by. A passage that is only
    # there to be found has none.
    sentences: tuple[tuple[str, str], ...] = ()
    # Whose voice each sentence carries, in the same order. Empty for facts and goals, which Python writes.
    voices: tuple[str, ...] = ()


@dataclass(frozen=True)
class Gap:
    """Something the project can't measure, and the words in a question that ask for it."""

    id: str
    missing: str
    triggers: tuple[str, ...]


# Triggers are regular expressions, matched against the question in lower case.
GAPS = (
    Gap(
        "women-2026",
        "There is no measured data on pressing, phases of play or team shape for the women's team at the 2026 "
        "W Championship or in any match under Casey Stoney. Only articles describe it.",
        (r"w championship", r"women.*(\bmexico\b|\bjamaica\b|\bpanama\b|\bdenmark\b|\b2026\b)", r"under (casey )?stoney"),
    ),
    Gap(
        "what-if",
        "This asks what would have happened in a different match. The data only shows what did happen.",
        (r"^(would|could|might)\b.*\bhave\b", r"what if\b", r"\bif (canada|they|marsch|stoney) had\b"),
    ),
    Gap(
        "prediction",
        "This asks for a prediction. The data only describes matches that have been played.",
        (r"\bwho will\b", r"\bwill (canada|the (wo)?men|they) (win|beat|qualify|reach|score)\b", r"\bpredict"),
    ),
    Gap(
        "player-pressing",
        "There is no fair measure of how much each player presses. The pressing numbers are for the whole team.",
        (r"\b(which|what|who)\b.*\b(player|presser|defender|forward|midfielder)\b.*\b(press|lazi|worst|best|hard)",
         r"\blaz(y|iest)\b"),
    ),
)  # fmt: skip


# Why a question has no answer, in fixed words. A draft picks one by its ID, because the page shows it.
NO_ANSWER = "not-in-evidence"
MAIN_CLAIM_FAILED = "main-claim-failed"
REASONS = {gap.id: gap.missing for gap in GAPS} | {
    "only-articles": "Only articles describe this. The project has no measurement that answers the question.",
    "unproven": "The question assumes something that the evidence does not show.",
    NO_ANSWER: "The evidence gathered does not answer this question.",
    MAIN_CLAIM_FAILED: "The evidence did not support an answer that passed every check.",
}


def match_gaps(question: str) -> list[Gap]:
    """Find the gaps a question falls into.

    Args:
        question: The question as asked.

    Returns:
        Gaps whose triggers match, in order.
    """
    return [gap for gap in GAPS if any(re.search(trigger, question.lower()) for trigger in gap.triggers)]


def _number(value: float) -> str:
    """Write a number without padding, to two decimals."""
    return f"{round(value, 2):g}"


def _standing(value: float, others: Sequence[float]) -> frozenset[str]:
    """Say where a value sits among others. A claim may only compare what this allows."""
    found = set()
    if all(value > other for other in others):
        found.add("highest")
    if all(value < other for other in others):
        found.add("lowest")
    higher, lower = sum(other > value for other in others), sum(other < value for other in others)
    if lower > higher:
        found.add("above")
    if higher > lower:
        found.add("below")
    return frozenset(found) if others else frozenset()


def _opening(team_set: TeamSet) -> str:
    """Say which tournament and team a sentence is about."""
    when = "At the 2026 World Cup" if team_set is MEN else "At Paris 2024, before Casey Stoney"
    return f"{when}, Canada's {team_set.key}"


def _did(metric_id: str, value: float, unit: str, per: str = "") -> str:
    """Write what Canada did, with the number in place."""
    words = METRIC_WORDS[metric_id]
    one = value == 1
    words = re.sub(r"\{(\w+)\|(\w+)\}", lambda match: match[2 if one else 1], words)
    words = re.sub(r"\{(s|es)\}", "" if one else r"\1", words)
    return words.replace("{v}", f"{_number(value)}{_sentence_unit(unit)}").replace("{per}", per)


def _sentence_unit(unit: str) -> str:
    """Write a unit after a number. "xG" is already in the metric's words."""
    return "" if unit == "xG" else _unit(unit)


def _above_or_below(value: float, other: float, unit: str) -> str:
    """Compare Canada with its opponent or opponents, in one of three fixed ways."""
    relation = "above" if value > other else "below" if value < other else "the same as"
    return f"{relation} their opponents' {_number(other)}{_sentence_unit(unit)}"


def _without(team_set: TeamSet) -> str:
    """Name the match that is missing from the men's averages, ranks, highest and lowest. The women's leave none out.

    The match is left out for both teams that played it, so this does not say that only Canada's numbers leave it out.
    """
    return f", without the {EXCLUDED_OPPONENT} match" if team_set is MEN else ""


def average_sentences(
    team_set: TeamSet, metric_id: str, unit: str, value: float, matches: int, opponent: float | None, place: int | None
) -> tuple[tuple[str, str], ...]:
    """Write every sentence a claim may use about an average.

    Args:
        team_set: Canada's men or women.
        metric_id: A metric on the menu.
        unit: Its unit.
        value: Canada's average, rounded to two decimals.
        matches: How many matches it covers.
        opponent: The opponents' average in the same matches, if known.
        place: Canada's rank in the tournament, if known. 1 is the highest number.

    Returns:
        (name, sentence) pairs.
    """
    if metric_id not in METRIC_WORDS:
        return ()
    did = f"{_opening(team_set)} {_did(metric_id, value, unit, ' a match')} on average"
    over = f"over {spelled(matches)} matches{_without(team_set)}"
    found = [("number", f"{did} {over}.")]
    if opponent is not None:
        found.append(("against_opponents", f"{did} {over}, {_above_or_below(value, opponent, unit)}."))
    if place is not None:
        end = ", counting from the longest time" if unit == "s" else ""
        found.append(("rank", f"{did}, {ordinal(place)} of {team_set.size} teams {over}{end}."))
    return tuple(found)


def spelled(count: int) -> str:
    """Write a small count as a word, for a sentence.

    Args:
        count: A whole number.

    Returns:
        The word up to nine, and digits from ten.
    """
    words = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
    return words[count] if count < len(words) else str(count)


class Tools:
    """Runs lookups against one facts table and one library."""

    def __init__(self, paths: Paths, library: Library) -> None:
        self.paths = paths
        self.library = library
        self.metrics = {
            metric_id: (label, unit)
            for metric_id, label, unit in self._rows("select metric_id, label, unit from dim_metric order by metric_id")
        }
        self.metrics[PRESSURES] = ("Pressures per 50% of opponent possession", "count")

    def _rows(self, sql: str, values: Sequence = ()) -> list[tuple]:
        """Run a read-only query with its values passed separately."""
        with duckdb.connect(str(self.paths.database), read_only=True) as connection:
            return connection.execute(sql, list(values)).fetchall()

    def menu(self) -> dict:
        """List what the plan can choose from.

        Returns:
            Tool arguments the model may use: metrics, principles, matches, goals and gaps. It says which metrics
            only the men have, and which match the averages leave out.
        """
        matches = self._rows(
            """
            select match_id, tournament_year, home.team_name || ' v ' || away.team_name, stage
            from dim_match
            inner join dim_team as home on home_team_id = home.team_id
            inner join dim_team as away on away_team_id = away.team_id
            where home_team_id in (?, ?) or away_team_id in (?, ?)
            order by match_date
            """,
            [MEN.canada, WOMEN.canada] * 2,
        )
        men_only = {
            row[0]
            for row in self._rows(
                "select metric_id from fct_team_match_metric where team_id in (?, ?) group by metric_id having bool_and(team_id = ?)",
                [MEN.canada, WOMEN.canada, MEN.canada],
            )
        }
        goals = self._rows("select goal_id, scorer, opponent, competition from dim_goal order by goal_id")
        return {
            "metrics": {
                metric_id: f"{label} ({unit})" + (", men only" if metric_id in men_only else "")
                for metric_id, (label, unit) in self.metrics.items()
            },
            "principles": PRINCIPLE_METRICS,
            "matches": {
                row[0]: f"{row[2]}, {row[3]}, {row[1]}" + (f". {LEFT_OUT}" if row[0] == EXCLUDED_MATCH else "")
                for row in matches
            },
            "goals": {row[0]: f"{row[1]} v {row[2]}, {row[3]}" for row in goals},
            "gaps": {gap.id: gap.missing for gap in GAPS},
        }

    def run(self, call: dict) -> list[Evidence]:
        """Run one step of a plan.

        Args:
            call: The tool's name under "tool", and its arguments.

        Returns:
            What the tool found. list_gaps finds nothing to cite, so it returns none.

        Raises:
            ToolError: The tool or an argument is not on the menu.
        """
        name = call.get("tool")
        if name == "search_passages":
            return self.search_passages(call.get("query") or "", call.get("team"), call.get("principle"))
        if name == "get_metric":
            return self.get_metric(call.get("team"), call.get("metric_id"), call.get("match_id"))
        if name == "rank_metric":
            return self.rank_metric(call.get("team"), call.get("metric_id"))
        if name == "get_goal":
            return self.get_goal(call.get("goal_id"))
        if name == "list_gaps":
            return []
        raise ToolError(f"{name} is not a tool")

    def search_passages(self, query: str, team: str | None = None, principle: str | None = None) -> list[Evidence]:
        """Find five passages in the library.

        Args:
            query: What to look for.
            team: "men" or "women", to leave out the other team.
            principle: "press", "attack_quickly" or "compact".

        Returns:
            Up to five passages. They carry no readings, so a claim can't take a number from them.

        Raises:
            ToolError: The query is empty, or a filter is unknown.
        """
        if not query.strip():
            raise ToolError("search_passages needs a query")
        if team not in (None, *TEAM_SETS) or principle not in (None, "press", "attack_quickly", "compact"):
            raise ToolError("search_passages got an unknown filter")
        return [passage_evidence(passage) for passage in self.library.search(query, team, principle)]

    def _check(self, team: str | None, metric_id: str | None) -> TeamSet:
        """Return the team set, or stop if the plan named something unknown."""
        if team not in TEAM_SETS:
            raise ToolError("team must be men or women")
        if metric_id not in self.metrics:
            raise ToolError(f"{metric_id} is not a metric")
        return TEAM_SETS[team]

    def get_metric(self, team: str | None, metric_id: str | None, match_id: str | None = None) -> list[Evidence]:
        """Look up Canada's number, as an average or match by match.

        Args:
            team: "men" or "women".
            metric_id: A metric on the menu.
            match_id: One match, "each" for every match that counts, or None
                for the average.

        Returns:
            One fact, or one per match. Each holds the opponents' number too.

        Raises:
            ToolError: The metric was not measured for that team or match.
        """
        team_set = self._check(team, metric_id)
        rows = self._shape_rows(team, metric_id) if metric_id.startswith("shape.") else self._metric_rows(team_set, metric_id)
        counted = [row for row in rows if row["match_id"] != EXCLUDED_MATCH]
        chosen = counted if match_id in (None, "each") else [row for row in rows if row["match_id"] == match_id]
        if not chosen:
            raise ToolError(f"{metric_id} was not measured for the {team} in {match_id or 'any match'}")
        if match_id is None:
            return [self._average(team_set, metric_id, chosen)]
        return [self._one_match(team_set, metric_id, row, counted) for row in chosen]

    def _metric_rows(self, team_set: TeamSet, metric_id: str) -> list[dict]:
        """Read one metric for Canada and its opponent in each match."""
        rows = self._rows(
            """
            select match_id, home.team_name || ' v ' || away.team_name, source_url, canada.source_page,
                canada.value, opponent.value
            from fct_team_match_metric as canada
            inner join fct_team_match_metric as opponent using (match_id, metric_id, source_id)
            inner join dim_match using (match_id)
            inner join dim_team as home on home_team_id = home.team_id
            inner join dim_team as away on away_team_id = away.team_id
            where canada.team_id = ? and opponent.team_id != canada.team_id and metric_id = ?
                and canada.value is not null and opponent.value is not null
            order by match_date
            """,
            [team_set.canada, metric_id],
        )
        return [dict(zip(("match_id", "name", "url", "page", "value", "opponent"), row, strict=True)) for row in rows]

    def _shape_rows(self, team: str, metric_id: str) -> list[dict]:
        """Read one shape number per match, if stage 3 confirmed what the numbers mean."""
        if not (self.paths.output_dir / BLOCK_SHAPES_NAME).exists():
            raise ToolError("The team shape readings have not been confirmed")
        _, block, part = metric_id.split(".")
        names = {row[0]: row[1] for row in self._rows(
            """
            select match_id, home.team_name || ' v ' || away.team_name
            from dim_match
            inner join dim_team as home on home_team_id = home.team_id
            inner join dim_team as away on away_team_id = away.team_id
            """
        )}  # fmt: skip
        matches: dict[str, dict] = {}
        for reading in load_shapes(self.paths)[team]:
            if reading.block == block:
                match = matches.setdefault(reading.match_id, {"match_id": reading.match_id, "name": names[reading.match_id]})
                side = "value" if reading.team_id == TEAM_SETS[team].canada else "opponent"
                match |= {side: getattr(reading, part), "url": reading.source_url, "page": reading.page}
        return list(matches.values())

    def _average(self, team_set: TeamSet, metric_id: str, rows: list[dict]) -> Evidence:
        """Average one metric over the matches that count."""
        label, unit = self.metrics[metric_id]
        value, opponent = (round(fmean(row[side] for row in rows), 2) for side in ("value", "opponent"))
        return Evidence(
            kind="fact",
            id=f"{team_set.key}:{metric_id}:average",
            label=f"{label}, average over {len(rows)} matches{_without(team_set)}, {team_set.tournament}",
            url=_source_url(team_set),
            text=(
                f"Canada's {team_set.key}, {team_set.tournament}: {label} averaged {_number(value)}{_unit(unit)} over "
                f"{len(rows)} matches. Their opponents averaged {_number(opponent)}{_unit(unit)} in the same matches."
                + _meaning(metric_id)
                + _notes(team_set)
            ),
            readings=(
                Reading("value", value, unit),
                Reading("value", opponent, unit),
                Reading("matches", len(rows)),
            ),
            team_set=team_set.key,
            metric_id=metric_id,
            standing=_standing(value, [opponent]) - {"highest", "lowest"},
            sentences=average_sentences(team_set, metric_id, unit, value, len(rows), opponent, None),
        )

    def _one_match(self, team_set: TeamSet, metric_id: str, row: dict, counted: list[dict]) -> Evidence:
        """Describe Canada's number in one match. One ID always gives the same fact, however it was looked up."""
        label, unit = self.metrics[metric_id]
        text = (
            f"Canada's {team_set.key}, {team_set.tournament}, {row['name']}: {label}: {_number(row['value'])}"
            f"{_unit(unit)} for Canada and {_number(row['opponent'])}{_unit(unit)} for the opponent."
        )
        readings = [Reading("value", row["value"], unit), Reading("value", row["opponent"], unit)]
        standing = _standing(row["value"], [row["opponent"]]) - {"highest", "lowest"}
        if row in counted and len(counted) > 1:
            among = _standing(row["value"], [other["value"] for other in counted if other is not row])
            for extreme in sorted(among & {"highest", "lowest"}):
                text += f" That was Canada's {extreme} in the {len(counted)} matches that count{_without(team_set)}."
                standing |= {extreme}
            readings.append(Reading("matches", len(counted)))
        text += _meaning(metric_id)
        if row["match_id"] == EXCLUDED_MATCH:
            text += f" {EXCLUDED_REASON}"
        elif team_set is WOMEN:
            text += f" {PARIS_NOTE}"
        opponent = next(name for name in row["name"].split(" v ") if name != "Canada")
        sentences = []
        if metric_id in METRIC_WORDS:
            did = f"{_opening(team_set)} {_did(metric_id, row['value'], unit)} against {opponent}"
            end = ". This match is left out of every average." if row["match_id"] == EXCLUDED_MATCH else "."
            sentences = [("number", did + end), ("against_opponents", f"{did}, {_above_or_below(row['value'], row['opponent'], unit)}{end}")]
            sentences += [
                (extreme, f"{did}, their {extreme} in the {spelled(len(counted))} matches that count{_without(team_set)}{end}")
                for extreme in ("highest", "lowest")
                if extreme in standing
            ]
        return Evidence(
            kind="fact",
            id=f"{team_set.key}:{metric_id}:{row['match_id']}",
            label=f"{label}, {row['name']}, {team_set.tournament}",
            url=row["url"] + (f"#page={row['page']}" if row["page"] else ""),
            text=text,
            readings=tuple(readings),
            team_set=team_set.key,
            metric_id=metric_id,
            standing=standing,
            opponent=opponent,
            sentences=tuple(sentences),
        )

    def rank_metric(self, team: str | None, metric_id: str | None) -> list[Evidence]:
        """Rank Canada's average against the other teams in the same tournament.

        Args:
            team: "men", ranked among 48, or "women", ranked among 12.
            metric_id: A metric on the menu, other than a shape.

        Returns:
            One fact.

        Raises:
            ToolError: Not every team has the metric, so a rank would be unfair.
        """
        team_set = self._check(team, metric_id)
        if metric_id == PRESSURES:
            ranking = rank_teams(self.paths)[team_set.key, metric_id]
            averages, matches = ranking.values, ranking.matches
        else:
            rows = self._rows(
                """
                select team_id, avg(value), count(value)
                from fct_team_match_metric inner join dim_team using (team_id)
                where metric_id = ? and team_set = ? and match_id != ?
                group by team_id
                """,
                [metric_id, team_set.key, EXCLUDED_MATCH],
            )
            # Rounded so that equal averages compare as equal.
            averages = {team_id: round(value, 6) for team_id, value, _ in rows if value is not None}
            matches = next((count for team_id, _, count in rows if team_id == team_set.canada), 0)
        if metric_id.startswith("shape.") or len(averages) != team_set.size:
            raise ToolError(f"{metric_id} can't be ranked for the {team}")
        value = averages[team_set.canada]
        rank = 1 + sum(other > value for other in averages.values())
        label, unit = self.metrics[metric_id]
        return [
            Evidence(
                kind="fact",
                id=f"{team_set.key}:{metric_id}:rank",
                label=f"{label}, {ordinal(rank)} of {team_set.size}, {matches} matches{_without(team_set)}, {team_set.tournament}",
                url=_source_url(team_set),
                text=(
                    f"Canada's {team_set.key}, {team_set.tournament}: {label} averaged {_number(value)}{_unit(unit)} over "
                    f"{matches} matches, {ordinal(rank)} of {team_set.size} teams, where 1st is the highest number."
                    + _meaning(metric_id)
                    + _notes(team_set)
                ),
                readings=(
                    Reading("value", round(value, 2), unit),
                    Reading("rank", rank),
                    Reading("teams", team_set.size),
                    Reading("matches", matches),
                ),
                team_set=team_set.key,
                metric_id=metric_id,
                standing=_standing(value, [other for key, other in averages.items() if key != team_set.canada]),
                sentences=average_sentences(team_set, metric_id, unit, round(value, 2), matches, None, rank),
            )
        ]

    def get_goal(self, goal_id: str | None = None) -> list[Evidence]:
        """Look up a goal and its key moment, or how all the goals started.

        Args:
            goal_id: A goal on the menu, or None for a count of how they started.

        Returns:
            One goal, or one summary of every goal with event data.

        Raises:
            ToolError: The goal is not on the menu.
        """
        rows = self._rows(
            """
            select goal_id, team_id, opponent, competition, scorer, minute, start_type, source_url, player_name, category,
                why, off_ball_source, visible_players, opponents_goal_side, opponents_bypassed, receiver_space
            from dim_goal inner join fct_goal_moment using (goal_id)
            order by goal_id
            """
        )
        names = (
            "goal_id", "team_id", "opponent", "competition", "scorer", "minute", "start_type", "url", "player", "category",
            "why", "off_ball", "visible", "goal_side", "bypassed", "space",
        )  # fmt: skip
        goals = [dict(zip(names, row, strict=True)) for row in rows]
        if goal_id is None:
            return [_goal_starts(goals)]
        goal = next((goal for goal in goals if goal["goal_id"] == goal_id), None)
        if goal is None:
            raise ToolError(f"{goal_id} is not a goal with event data")
        return [_goal_evidence(goal)]

    def list_gaps(self) -> list[Gap]:
        """List what the project can't measure.

        Returns:
            Every known gap.
        """
        return list(GAPS)


def passage_evidence(passage: Passage) -> Evidence:
    """Turn a passage into evidence.

    Args:
        passage: A passage from the library.

    Returns:
        Evidence with no readings. Its sentences are named s1, s2 and so on.
    """
    when = f", {passage.date}" if passage.date else ""
    recent = (passage.date or "") >= WOMEN_2026
    return Evidence(
        kind="passage",
        id=passage.passage_id,
        label=f"{passage.publisher}: {passage.title}",
        url=passage.url,
        text=f"{passage.publisher}, {passage.title}{when}. {passage.heading}\n{passage.text}".replace(". \n", ".\n"),
        team_set=passage.team,
        reported=recent and (passage.team == "women" or (passage.team == "both" and bool(ABOUT_WOMEN.search(passage.text)))),
        covers_women=recent and passage.team == "both",
        sentences=tuple((f"s{number}", sentence) for number, sentence in enumerate(passage.sentences, 1)),
        voices=passage.voices,
    )


def _source_url(team_set: TeamSet) -> str:
    """Return the page an average can be checked against."""
    return MEN_CSV_URL if team_set is MEN else WOMEN_REPORTS_URL


def _unit(unit: str) -> str:
    """Write a unit after a number. Counts have none."""
    return {"%": "%", "count": ""}.get(unit, f" {unit}")


def _meaning(metric_id: str) -> str:
    """Say what a percentage for a phase of play is a share of."""
    if metric_id.startswith("phase.out_of_possession."):
        return " This is a share of the time without the ball."
    return " This is a share of possession." if metric_id.startswith("phase.in_possession.") else ""


def _notes(team_set: TeamSet) -> str:
    """Return the limits that travel with an average."""
    return f" {EXCLUDED_NAME} is left out. {EXCLUDED_REASON}" if team_set is MEN else f" {PARIS_NOTE}"


def _goal_evidence(goal: dict) -> Evidence:
    """Describe one goal, its key moment and the players around it."""
    team = "women" if goal["team_id"] == WOMEN.canada else "men"
    scorer = "an own goal" if goal["scorer"] == "own goal" else f"scored by {goal['scorer']}"
    readings = [Reading("minute", goal["minute"]), Reading("value", 20, "s")]
    moment = "at the key moment" if goal["off_ball"] == "360" else "at the shot, not at the key moment"
    players = (
        f"The camera showed {goal['visible']} players {moment}. Of those, {goal['goal_side']} were opponents nearer the "
        "goal line than the ball, goalkeeper included."
    )
    readings += [Reading("count", goal["visible"]), Reading("count", goal["goal_side"])]
    if goal["bypassed"] is not None:
        players += f" The {goal['category'].replace('_', ' ')} took {goal['bypassed']} opponents out of the play."
        readings.append(Reading("count", goal["bypassed"]))
    if goal["space"] is not None:
        players += f" The receiver was {_number(goal['space'])} yards from the nearest visible opponent."
        readings.append(Reading("value", round(goal["space"], 2), "yards"))
    return Evidence(
        kind="goal",
        id=f"goal:{goal['goal_id']}",
        label=f"Goal v {goal['opponent']}, {goal['competition']}",
        url=goal["url"],
        text=(
            f"Canada's {team} v {goal['opponent']}, {goal['competition']}: goal in minute {goal['minute']}, {scorer}. "
            f"The move started from {goal['start_type'].replace('_', ' ')}. Key moment, picked by rule: {goal['player']}'s "
            f"{goal['category'].replace('_', ' ')}, the biggest swing before the goal. {goal['why']} {players} The rule sees the ball, "
            f"not the runs, and does not say what caused the goal."
        ),
        readings=tuple(readings),
        team_set=team,
        sentences=_goal_sentences(goal, team),
    )


def _goal_sentences(goal: dict, team: str) -> tuple[tuple[str, str], ...]:
    """Write every sentence a claim may use about one goal. None of them gives a cause."""
    competition, year = goal["competition"].rsplit(" ", 1)
    match = f"against {goal['opponent']} at the {year} {competition}"
    own_goal = goal["scorer"] == "own goal"
    this_goal = f"the own goal {match}" if own_goal else f"{goal['scorer']}'s goal {match}"
    action = f"{goal['player']}'s {goal['category'].replace('_', ' ').replace('throw in', 'throw-in')}"
    at_moment = f"At the key moment before {this_goal}" if goal["off_ball"] == "360" else f"At the shot for {this_goal}"
    scored = f"An own goal counted for Canada's {team}" if own_goal else f"{goal['scorer']} scored for Canada's {team}"
    found = [
        ("scorer", f"{scored} {match}, in minute {goal['minute']}."),
        ("start", f"The move before {this_goal} started from {_start(goal['start_type'])}."),
        (
            "key_moment",
            f"The key moment before {this_goal}, picked by a rule, was {action}: the biggest swing in Canada's chance of "
            "scoring in the 20 seconds before the goal.",
        ),
        (
            "players",
            f"{at_moment}, the camera showed {goal['visible']} players. Of those, {goal['goal_side']} were opponents nearer the "
            "goal line than the ball, goalkeeper included.",
        ),
    ]
    if goal["bypassed"] is not None:
        found.append(("taken_out", f"Before {this_goal}, {action} took {goal['bypassed']} opponents out of the play."))
    if goal["space"] is not None:
        found.append(
            ("receiver", f"Before {this_goal}, {action} found a receiver {_number(goal['space'])} yards from the nearest visible opponent.")
        )
    return tuple(found)


def _start(start_type: str) -> str:
    """Write how a move started, with its article."""
    return _START_WORDS.get(start_type, start_type.replace("_", " "))


def _goal_starts(goals: list[dict]) -> Evidence:
    """Count how the goals started. Python counts, so no model has to."""
    counts = Counter(goal["start_type"] for goal in goals)
    set_pieces = sum(counts[start] for start in SET_PIECES)
    competitions = sorted({goal["competition"] for goal in goals}, key=lambda name: name[-4:])
    opening = f"Of {len(goals)} goals by Canada's men and women with open event data, from {competitions[0][-4:]} to {competitions[-1][-4:]}"
    starts = [f"{count} from {_start(start)}" for start, count in sorted(counts.items())]
    starts[0] = starts[0].replace(" from", " started from", 1)
    listed = ", ".join(f"{count} from {start.replace('_', ' ')}" for start, count in sorted(counts.items()))
    return Evidence(
        kind="goal",
        id="goal:starts",
        label=f"How {len(goals)} Canada goals started, 2022 to 2024",
        url="https://github.com/statsbomb/open-data",
        text=(
            f"Of Canada's {len(goals)} goals with open event data, {set_pieces} started from a throw-in, corner or free kick. "
            f"All starts: {listed}. The goals are from {', '.join(competitions)}, for the men and the women together, "
            f"between 2022 and 2024. This is a small sample, and none of the goals is from 2026."
        ),
        readings=(
            Reading("count", len(goals)),
            Reading("count", set_pieces),
            *(Reading("count", count) for count in sorted(set(counts.values()))),
        ),
        standing=frozenset({"above"}) if set_pieces * 2 > len(goals) else frozenset(),
        sentences=(
            ("set_pieces", f"{opening}, {set_pieces} started from a throw-in, corner or free kick. The sample is small."),
            ("all_starts", f"{opening}, {', '.join(starts[:-1])} and {starts[-1]}. The sample is small."),
        ),
    )


def evidence_block(evidence: Sequence[Evidence], with_sentences: bool = False) -> str:
    """Write evidence as JSON for a prompt.

    "<" is escaped, so text from a passage can't close the block it sits in.

    Args:
        evidence: What a model is allowed to see.
        with_sentences: Add the sentences a draft can pick, and whose voice each one from a passage carries. The judge does not
            get this list, so it compares a claim with the evidence itself.

    Returns:
        A JSON list of id, kind and text, and sentences and voices if asked for.
    """
    content = [
        {"id": item.id, "kind": item.kind, "text": item.text}
        | ({"sentences": dict(item.sentences)} if with_sentences and item.sentences else {})
        | ({"voices": dict(zip(dict(item.sentences), item.voices, strict=True))} if with_sentences and item.voices else {})
        for item in evidence
    ]
    return json.dumps(content, ensure_ascii=False, indent=1).replace("<", "\\u003c")
