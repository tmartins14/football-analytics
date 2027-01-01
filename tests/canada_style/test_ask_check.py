"""Tests for the lookups and for the checks that code runs on each claim."""

import pytest

from ai.canada_style.ask.check import Claim, check_claim
from ai.canada_style.ask.index import Library, Passage
from ai.canada_style.ask.tools import Evidence, Reading, ToolError, Tools, match_gaps, passage_evidence

HIGH_PRESS = "phase.out_of_possession.high_press"
WOMEN = f"women:{HIGH_PRESS}:rank"
MEN = "men:rank"
SHAPE = "women:shape.mid.length_m:average"
CORNERS = "men:set_play.summary.total_corners:2026-M090-CAN-MAR"
DAVIES = "goal:3857281-1"
PARIS = "At Paris 2024, before Casey Stoney, the women"


def _passage(passage_id, text, team="men", date="2025-01-01"):
    return passage_evidence(
        Passage(passage_id, passage_id, "Title", "", text, "https://example.com", "TSN", date, team, "press", None)
    )


@pytest.fixture(scope="module")
def tools(facts):
    """Lookups on the fixture facts table. Nothing here searches the library."""
    return Tools(facts, Library([]))


@pytest.fixture(scope="module")
def evidence(tools):
    """Real lookups, plus the men's rank, which needs all 48 teams."""
    men = Evidence(
        kind="fact",
        id=MEN,
        label="High Press, 2026 World Cup",
        url="https://example.com",
        text="Canada's men, 2026 World Cup: High Press averaged 7.25% over 4 matches, 5th of 48 teams.",
        readings=(Reading("value", 7.25, "%"), Reading("rank", 5), Reading("teams", 48), Reading("matches", 4)),
        team_set="men",
        standing=frozenset({"above"}),
    )
    found = [
        men,
        *tools.rank_metric("women", HIGH_PRESS),
        *tools.get_metric("women", "shape.mid.length_m"),
        *tools.get_metric("men", "set_play.summary.total_corners", "2026-M090-CAN-MAR"),
        *tools.get_goal("3857281-1"),
        *tools.get_goal(),
        _passage("marsch", "Marsch wants more pressing. In 90% of matches the team runs more."),
        _passage("espn", "A compact 4-2-3-1 that presses selectively.", team="women", date="2026-12-11"),
    ]
    return {item.id: item for item in found}


# --- Lookups ---


def test_lookups_match_the_control_values(evidence):
    """The numbers are stage 1b's and stage 2's, with their ranks and sample sizes."""
    assert "averaged 5% over 4 matches, 2nd of 12 teams" in evidence[WOMEN].text
    assert "before Casey Stoney" in evidence[WOMEN].text
    assert "averaged 28.25 m over 4 matches" in evidence[SHAPE].text
    assert "11 for Canada" in evidence[CORNERS].text
    assert "Tajon Buchanan's cross" in evidence[DAVIES].text
    assert "8 goals with open event data, 5 started from" in evidence["goal:starts"].text


def test_averages_leave_out_qatar(tools):
    """Four of the men's five matches count. Qatar is found only by name, with the reason."""
    [average] = tools.get_metric("men", HIGH_PRESS)
    assert "averaged 7.25% over 4 matches" in average.text
    each = tools.get_metric("men", HIGH_PRESS, "each")
    assert len(each) == 4 and not any("QAT" in item.id for item in each)
    assert ["highest" in item.standing for item in each].count(True) == 1
    [qatar] = tools.get_metric("men", HIGH_PRESS, "2026-M027-CAN-QAT")
    assert "two players sent off" in qatar.text


@pytest.mark.parametrize(
    "call",
    [
        {"tool": "run_sql", "query": "select 1"},
        {"tool": "rank_metric", "team": "women", "metric_id": "key.goals'; drop table dim_goal; --"},
        {"tool": "rank_metric", "team": "women", "metric_id": "shape.mid.length_m"},
        {"tool": "rank_metric", "team": "men", "metric_id": HIGH_PRESS},
        {"tool": "get_metric", "team": "women", "metric_id": "key.xg_expected_goals"},
        {"tool": "get_goal", "goal_id": "nope"},
        {"tool": "search_passages", "query": " "},
    ],
)
def test_lookups_off_the_menu_are_refused(tools, call):
    """Unknown tools and metrics, unfair ranks and unmeasured numbers. The fixtures hold too few men's teams to rank."""
    with pytest.raises(ToolError):
        tools.run(call)


@pytest.mark.parametrize(
    ("question", "gap"),
    [
        ("How long was the women's team at the 2026 W Championship?", "women-2026"),
        ("Would Canada have won with ten men?", "what-if"),
        ("Who will win the next tournament?", "prediction"),
        ("Which defender is the worst at pressing?", "player-pressing"),
        ("How long was the women's team at Paris 2024?", None),
        ("What has Casey Stoney said about pressing opponents?", None),
    ],
)
def test_gaps_are_matched_by_the_question(question, gap):
    """A question about something measured matches no gap."""
    assert [item.id for item in match_gaps(question)] == ([gap] if gap else [])


# --- Claims that pass ---


@pytest.mark.parametrize(
    ("text", "ids"),
    [
        ("The men spent 7.25% of the time in a high press, 5th of 48 teams over four matches.", [MEN]),
        ("The men ranked fifth of 48 for high pressing, more than most, across 4 matches at the 2026 World Cup.", [MEN]),
        (f"{PARIS} spent 5 per cent of the time in a high press, second of 12 teams over four matches.", [WOMEN]),
        (f"{PARIS}'s mid-block averaged 28.25 metres over four matches, longer than their opponents' 27.75 m.", [SHAPE]),
        ("Canada won 11 corners against Morocco.", [CORNERS]),
        ("Buchanan's cross was the biggest swing before Davies's first-minute goal, and took four opponents out.", [DAVIES]),
        ("Five of eight goals started from a throw-in, corner or free kick, between 2022 and 2024.", ["goal:starts"]),
        ("Marsch wants more pressing.", ["marsch"]),
        ("ESPN reported a compact 4-2-3-1 that presses selectively.", ["espn"]),
        ('The coach "wants more pressing".', ["marsch"]),
    ],
)
def test_supported_claims_pass(evidence, text, ids):
    """Number words, units, formations and quotes are read correctly."""
    assert check_claim(Claim(text, tuple(ids)), evidence, "A question") == []


# --- Claims that are blocked ---


@pytest.mark.parametrize(
    ("text", "ids", "reason"),
    [
        ("The men spent 7.5% of the time in a high press over four matches.", [MEN], 'number "7.5%"'),
        ("The men spent 7.25 seconds in a high press over four matches.", [MEN], 'number "7.25 seconds"'),
        ("The men spent 7.25% of the time in a high press over five matches.", [MEN], 'count "5 matches"'),
        ("The men were 4th of 48 over four matches.", [MEN], 'rank "4th of 48"'),
        ("The men were fifth of 12 over four matches.", [MEN], 'rank "5th of 12"'),
        ("The men scored four goals over four matches.", [MEN], 'number "4"'),
        ("Davies scored in the second minute.", [DAVIES], "minute"),
        ("The men pressed high the most, over four matches.", [MEN], 'comparison "most"'),
        ("The men pressed high less than most, over four matches.", [MEN], 'comparison "less than most"'),
        ("The men pressed above average, over four matches.", [MEN], 'comparison "above average"'),
        ("Canada won twice as many corners.", [CORNERS], '"twice"'),
        ("The team runs more in 90% of matches.", ["marsch"], 'number "90%"'),
        ("Marsch wants a deeper line.", ["marsch"], 'comparison "deeper"'),
        ("The team reported a 4-3-3.", ["espn"], 'formation "4-3-3"'),
        ('The coach "wants calm".', ["marsch"], "quote"),
        ("The men pressed high.", ["men:made.up:rank"], "does not exist"),
        ("The men pressed high.", [], "cites nothing"),
        ("The men pressed high, 5th of 48.", [MEN], "number of matches"),
        ("The women were 2nd of 12 over four matches.", [WOMEN], "Paris 2024, before Casey Stoney"),
        ("The women play a compact 4-2-3-1.", ["espn"], '"reported"'),
        ("Buchanan's cross led to the goal.", [DAVIES], "gives a cause"),
        (f"{PARIS} were 2nd of 12 and the men 5th of 48, over four matches.", [WOMEN, MEN], "can't be in one claim"),
        ("The men were 5th of 48 over four matches, and Davies scored.", [MEN, DAVIES], "StatsBomb"),
        ("The men pressed high. " * 14, ["marsch"], "characters long"),
    ],
)
def test_unsupported_claims_are_blocked(evidence, text, ids, reason):
    """Each broken rule is named, so the retry knows what to fix."""
    problems = check_claim(Claim(text, tuple(ids)), evidence, "A question")
    assert any(reason in problem for problem in problems), problems
