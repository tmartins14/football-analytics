"""Tests for the lookups and for the checks that code runs on each claim."""

import pytest

from ai.canada_style.ask.check import Claim, check_claim
from ai.canada_style.ask.index import Library, Passage, read_passages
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


# --- Whom a comparison is with ---

BOSNIA = f"men:{HIGH_PRESS}:2026-M003-CAN-BIH"
SWITZERLAND = f"men:{HIGH_PRESS}:2026-M051-SUI-CAN"
MOROCCO = f"men:{HIGH_PRESS}:2026-M090-CAN-MAR"
AVERAGE = f"men:{HIGH_PRESS}:average"


@pytest.fixture(scope="module")
def compared(tools, evidence):
    """High press match by match, its average, and everything in the other fixture."""
    found = [*tools.get_metric("men", HIGH_PRESS, "each"), *tools.get_metric("men", HIGH_PRESS)]
    return evidence | {item.id: item for item in found}


@pytest.mark.parametrize("team", ["men", "women"])
def test_one_id_is_one_fact(tools, team):
    """A match looked up by name and the same match found with "each" are identical, for every metric."""
    for metric_id in tools.metrics:
        try:
            each = tools.get_metric(team, metric_id, "each")
        except ToolError:
            continue
        for item in each:
            assert tools.get_metric(team, metric_id, item.id.rsplit(":", 1)[1]) == [item]


@pytest.mark.parametrize(
    ("text", "ids"),
    [
        ("Canada spent more time in a high press than Bosnia and Herzegovina, 6% against 2%.", [BOSNIA]),
        ("Canada spent more time in a high press than Bosnia, 6% against 2%.", [BOSNIA]),
        ("Against Bosnia, Canada spent more time in a high press, 6% to 2%.", [BOSNIA]),
        ("Bosnia and Herzegovina spent less time in a high press than Canada, 2% against 6%.", [BOSNIA]),
        ("Canada spent 6% of the time in a high press, while Bosnia spent less, at 2%.", [BOSNIA]),
        ("Canada spent its most time in a high press against Switzerland, 10%.", [SWITZERLAND]),
        ("Canada spent more time in a high press against Switzerland than in any other match that counts.", [SWITZERLAND]),
        ("Canada spent more time in a high press against Switzerland than against Bosnia, 10% and 6%.", [SWITZERLAND, BOSNIA]),
        ("Canada spent less time in a high press against Bosnia than against Switzerland, 6% and 10%.", [BOSNIA, SWITZERLAND]),
        ("Over four matches, the men averaged more time in a high press than their opponents.", [AVERAGE]),
        ("Canada won more corners than Morocco.", [CORNERS]),
        ("The men spent more time in a high press than most teams, over four matches.", [MEN]),
    ],
)
def test_true_comparisons_pass(compared, text, ids):
    """The direction is right for the opponent, or for the match, that the claim names."""
    assert check_claim(Claim(text, tuple(ids)), compared, "A question") == []


@pytest.mark.parametrize(
    ("text", "ids"),
    [
        ("Canada spent less time in a high press than Bosnia and Herzegovina, 6% against 2%.", [BOSNIA]),
        ("Against Bosnia, Canada spent less time in a high press, 6% to 2%.", [BOSNIA]),
        ("Bosnia and Herzegovina spent more time in a high press than Canada.", [BOSNIA]),
        ("Canada spent 6% of the time in a high press, while Bosnia spent more.", [BOSNIA]),
        ("Canada spent less time in a high press than Morocco.", [MOROCCO]),
        ("Canada spent its most time in a high press against Bosnia.", [BOSNIA]),
        ("Canada spent its most time in a high press against Bosnia, and 10% against Switzerland.", [BOSNIA, SWITZERLAND]),
        ("Canada spent more time in a high press against Bosnia than in any other match.", [BOSNIA]),
        ("Canada spent more time in a high press against Bosnia than against Switzerland.", [BOSNIA, SWITZERLAND]),
        ("Canada spent the most time in a high press of any team, 10% against Switzerland.", [SWITZERLAND]),
        ("Canada spent more time in a high press than any other team, 10% against Switzerland.", [SWITZERLAND]),
        ("Canada did not spend more time in a high press than Bosnia.", [BOSNIA]),
        ("Over four matches, the men averaged less time in a high press than their opponents.", [AVERAGE]),
        ("Over four matches, the men spent more time in a high press than most teams.", [AVERAGE]),
        ("The men spent more time in a high press than Argentina, over four matches.", [MEN]),
        ("The men spent more time in a high press than any other team, over four matches.", [MEN]),
        ("The men spent less time in a high press than most teams, over four matches.", [MEN]),
        ("The men spent most of the time in a high press, over four matches.", [MEN]),
    ],
)
def test_false_comparisons_are_blocked(compared, text, ids):
    """A number that is high against one thing is not high against another."""
    problems = check_claim(Claim(text, tuple(ids)), compared, "A question")
    assert any("supports the comparison" in problem for problem in problems), problems


# --- Comparisons about goals ---


@pytest.mark.parametrize(
    ("text", "ids"),
    [
        ("The key moment was Buchanan's cross, the biggest swing before the goal.", [DAVIES]),
        ("Buchanan's cross raised Canada's chance of scoring more than any other action in the 20 seconds before the goal.", [DAVIES]),
        ("Most of the goals started from a throw-in, corner or free kick, between 2022 and 2024.", ["goal:starts"]),
        ("More of the goals started from set pieces than from open play.", ["goal:starts"]),
    ],
)
def test_what_the_goal_rule_measured_passes(evidence, text, ids):
    """The rule picks the biggest swing before one goal, and Python counted how the goals started."""
    assert check_claim(Claim(text, tuple(ids)), evidence, "A question") == []


@pytest.mark.parametrize(
    ("text", "ids"),
    [
        ("Canada created the most chances of any team.", [DAVIES]),
        ("Davies scored the best goal of the tournament.", [DAVIES]),
        ("Canada created more chances than Croatia.", [DAVIES]),
        ("Davies scored faster than any other player.", [DAVIES]),
        ("Buchanan's cross was the biggest moment of the match.", [DAVIES]),
        ("Buchanan's cross was the biggest swing before any goal at the World Cup.", [DAVIES]),
        ("Most of the goals started from open play.", ["goal:starts"]),
        ("More of the goals started from open play than from set pieces.", ["goal:starts"]),
        ("Canada scored more goals from set pieces than any other team.", ["goal:starts"]),
        ("Canada created more chances.", ["goal:starts"]),
    ],
)
def test_other_comparisons_about_goals_are_blocked(evidence, text, ids):
    """One goal says nothing about chances, teams or quality."""
    problems = check_claim(Claim(text, tuple(ids)), evidence, "A question")
    assert any("supports the comparison" in problem for problem in problems), problems


# --- Articles about the women ---


@pytest.fixture(scope="module")
def library():
    """The real library, as evidence."""
    return {item.passage_id: passage_evidence(item) for item in read_passages()}


WANTS_CONTROL = "Casey Stoney wants the women's team to control the ball more"


@pytest.mark.parametrize(
    ("text", "ids"),
    [
        (f"{WANTS_CONTROL}.", ["tsn-style-03"]),
        ("Canada wants more possession and greater intensity.", ["tsn-style-03"]),
        ("Canada wants both national teams to attack at speed.", ["tsn-style-01"]),
        ("The women's team wants to stay compact.", ["tsn-style-02"]),
        ("Canadian teams will share one style.", ["tsn-style-05"]),
        ("Marsch and Stoney want one identity for every national team.", ["elite-soccer-marsch-01"]),
        ("Canada's women won the 2026 W Championship.", ["concacaf-w-final-01"]),
    ],
)
def test_articles_about_the_2026_women_need_reported(library, text, ids):
    """It does not matter whether the article is filed under the women or under both teams."""
    assert any('"reported"' in problem for problem in check_claim(Claim(text, tuple(ids)), library, "A question"))
    reported = Claim(f"It was reported: {text}", tuple(ids))
    assert check_claim(reported, library, "A question") == []


@pytest.mark.parametrize(
    ("text", "ids"),
    [
        ("Marsch favours a direct team that presses.", ["tsn-style-04"]),
        ("Marsch wants the men to press.", ["tsn-marsch-vision-02"]),
        ("A counter-press starts when a team loses the ball.", ["fifa-efi-explained-01"]),
    ],
)
def test_other_passages_need_no_reported(library, text, ids):
    """The men, and what a term means, are not the women's 2026 team."""
    assert check_claim(Claim(text, tuple(ids)), library, "A question") == []


# --- Paris 2024 in an article ---


@pytest.mark.parametrize(
    "text",
    [
        "The women won every group match, then lost to Germany on penalties.",
        "At Paris 2024, the women won every group match, then lost to Germany on penalties.",
        "Before Casey Stoney, the women won every group match, then lost to Germany on penalties.",
        "Andy Spence led the women's team after Bev Priestman left.",
        "At the 2024 Olympics, the women lost to Germany on penalties.",
    ],
)
def test_paris_results_from_an_article_say_so(library, text):
    """The rule covers any use of Paris 2024, not only its numbers."""
    problems = check_claim(Claim(text, ("cbc-paris-2024-01",)), library, "A question")
    assert any("Paris 2024, before Casey Stoney" in problem for problem in problems), problems


def test_paris_result_with_its_context_passes(library):
    """The same result passes once it says when it was."""
    text = f"{PARIS} won every group match, then lost to Germany on penalties."
    assert check_claim(Claim(text, ("cbc-paris-2024-01",)), library, "A question") == []
