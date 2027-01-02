"""Tests for the lookups and for the checks that code runs on each claim."""

import json
import re
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from ai.canada_style.ask.answer import Answerer, Question
from ai.canada_style.ask.check import Claim, check_claim, number_problems, write_claim
from ai.canada_style.ask.index import NOTES_URL, Library, Passage, read_passages
from ai.canada_style.ask.model_calls import ModelCaller, Reply, load_config
from ai.canada_style.ask.tools import (
    METRIC_WORDS,
    REASONS,
    TEAM_SETS,
    Evidence,
    Reading,
    ToolError,
    Tools,
    average_sentences,
    match_gaps,
    passage_evidence,
)
from ai.canada_style.export_visuals import ExportError

FIXED_ONLY = "uses one of its sentences"
HIGH_PRESS = "phase.out_of_possession.high_press"
WOMEN = f"women:{HIGH_PRESS}:rank"
MEN = "men:rank"
SHAPE = "women:shape.mid.length_m:average"
CORNERS = "men:set_play.summary.total_corners:2026-M090-CAN-MAR"
DAVIES = "goal:3857281-1"
PARIS = "At Paris 2024, before Casey Stoney, the women"


def _passage(passage_id, text, team="men", date="2025-01-01", publisher="TSN", sentences=()):
    return passage_evidence(
        Passage(passage_id, passage_id, "Title", "", text, "https://example.com", publisher, date, team, "press", None, sentences)
    )


def _offer(item, *sentences):
    """Let evidence offer these sentences, as if someone had added them to the library by mistake."""
    return replace(item, sentences=tuple((f"s{number}", sentence) for number, sentence in enumerate(sentences, 1)))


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
        sentences=average_sentences(TEAM_SETS["men"], HIGH_PRESS, "%", 7.25, 4, None, 5),
    )
    found = [
        men,
        *tools.rank_metric("women", HIGH_PRESS),
        *tools.get_metric("women", "shape.mid.length_m"),
        *tools.get_metric("men", "set_play.summary.total_corners", "2026-M090-CAN-MAR"),
        *tools.get_goal("3857281-1"),
        *tools.get_goal(),
        _passage("marsch", "Marsch wants more pressing. In 90% of matches the team runs more.", sentences=("Marsch wants more pressing.",)),
        _passage("espn", "A compact 4-2-3-1 that presses selectively.", team="women", date="2026-12-11", publisher="ESPN", sentences=("ESPN reported a compact 4-2-3-1 that presses selectively.",)),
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


AT_WORLD_CUP = "At the 2026 World Cup, Canada's men"
AT_PARIS = "At Paris 2024, before Casey Stoney, Canada's women"
NO_QATAR = "without the Qatar match"
DAVIES_GOAL = "Alphonso Davies's goal against Croatia at the 2022 World Cup"


@pytest.mark.parametrize(
    ("cited", "phrasing", "text"),
    [
        (MEN, "number", f"{AT_WORLD_CUP} spent 7.25% of their time without the ball in a high press on average over four matches, {NO_QATAR}."),
        (MEN, "rank", f"{AT_WORLD_CUP} spent 7.25% of their time without the ball in a high press on average, 5th of 48 teams over four matches, {NO_QATAR}."),
        (WOMEN, "rank", f"{AT_PARIS} spent 5% of their time without the ball in a high press on average, 2nd of 12 teams over four matches."),
        (
            SHAPE,
            "against_opponents",
            f"{AT_PARIS} had a mid-block 28.25 m long from back to front on average over four matches, above their opponents' 27.75 m.",
        ),
        (CORNERS, "number", f"{AT_WORLD_CUP} had 11 corners against Morocco."),
        (
            DAVIES,
            "key_moment",
            f"The key moment before {DAVIES_GOAL}, picked by a rule, was Tajon Buchanan's cross: the biggest swing in Canada's chance "
            "of scoring in the 20 seconds before the goal.",
        ),
        (DAVIES, "taken_out", f"Before {DAVIES_GOAL}, Tajon Buchanan's cross took 4 opponents out of the play."),
        (DAVIES, "scorer", "Alphonso Davies scored for Canada's men against Croatia at the 2022 World Cup, in minute 1."),
        (DAVIES, "start", f"The move before {DAVIES_GOAL} started from open play."),
        (
            "goal:starts",
            "set_pieces",
            "Of 8 goals by Canada's men and women with open event data, from 2022 to 2024, 5 started from a throw-in, corner or free "
            "kick. The sample is small.",
        ),
    ],
)
def test_python_writes_the_sentence(evidence, cited, phrasing, text):
    """The draft gives a name and an ID. Number, team, metric, rank and opponent come from the facts."""
    claim = write_claim(phrasing, cited, evidence)
    assert claim == Claim(text, (cited,))
    assert check_claim(claim, evidence, "A question") == []


@pytest.mark.parametrize(
    ("cited", "text"),
    [("marsch", "Marsch wants more pressing."), ("espn", "ESPN reported a compact 4-2-3-1 that presses selectively.")],
)
def test_code_copies_a_sentence_from_a_passage(evidence, cited, text):
    """A formation is read correctly, and a wish for more is not a comparison."""
    claim = write_claim("s1", cited, evidence)
    assert claim == Claim(text, (cited,))
    assert check_claim(claim, evidence, "A question") == []


@pytest.mark.parametrize(
    "text",
    ["Marsch wants more pressing", "marsch wants more pressing.", "Marsch wants more pressing. ", 'Marsch "wants more pressing".', "Marsch wants pressing."],
)
def test_a_sentence_has_to_match_exactly(evidence, text):
    """Close is not enough."""
    assert any(FIXED_ONLY in problem for problem in check_claim(Claim(text, ("marsch",)), evidence, "A question"))


@pytest.mark.parametrize("ids", [("espn",), ("marsch", "espn"), (MEN,), ("marsch", MEN)])
def test_a_sentence_belongs_to_one_piece_of_evidence(evidence, ids):
    """It can't be shown under another source, or beside one that says nothing of the kind."""
    assert any(FIXED_ONLY in problem for problem in check_claim(Claim("Marsch wants more pressing.", ids), evidence, "A question"))


@pytest.mark.parametrize(
    ("text", "ids"),
    [
        ("The men spent 7.25% of the time in a high press, 5th of 48 teams over four matches.", [MEN]),
        ("The men spent more time in a high press than most teams, over four matches.", [MEN]),
        ("Canada won 11 corners against Morocco.", [CORNERS]),
        ("Buchanan's cross was the biggest swing before Davies's first-minute goal, and took four opponents out.", [DAVIES]),
        ("Most of the goals started from a throw-in, corner or free kick, between 2022 and 2024.", ["goal:starts"]),
        ("Marsch wants the men to press more.", ["marsch"]),
        ("ESPN reported that the women press selectively.", ["espn"]),
    ],
)
def test_a_models_own_words_are_blocked_even_if_true(evidence, text, ids):
    """Code can't tell them from a false claim with the same numbers."""
    assert any("uses one of its sentences" in problem for problem in check_claim(Claim(text, tuple(ids)), evidence, "A question"))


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
        ("The men pressed high the most, over four matches.", [MEN], FIXED_ONLY),
        ("The men pressed high less than most, over four matches.", [MEN], FIXED_ONLY),
        ("The men pressed above average, over four matches.", [MEN], FIXED_ONLY),
        ("Canada won twice as many corners.", [CORNERS], FIXED_ONLY),
        ("The team runs more in 90% of matches.", ["marsch"], 'number "90%"'),
        ("Marsch wants a deeper line.", ["marsch"], FIXED_ONLY),
        ("The team reported a 4-3-3.", ["espn"], 'formation "4-3-3"'),
        ('The coach "wants calm".', ["marsch"], FIXED_ONLY),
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


PRESSED = f"{AT_WORLD_CUP} spent {{}} of their time without the ball in a high press"


@pytest.mark.parametrize(
    ("cited", "phrasing", "text"),
    [
        (BOSNIA, "against_opponents", f"{PRESSED.format('6%')} against Bosnia and Herzegovina, above their opponents' 2%."),
        (SWITZERLAND, "highest", f"{PRESSED.format('10%')} against Switzerland, their highest in the four matches that count, {NO_QATAR}."),
        (AVERAGE, "against_opponents", f"{PRESSED.format('7.25%')} on average over four matches, {NO_QATAR}, above their opponents' 2.75%."),
        (CORNERS, "against_opponents", f"{AT_WORLD_CUP} had 11 corners against Morocco, above their opponents' 1."),
    ],
)
def test_true_comparisons_are_offered(compared, cited, phrasing, text):
    """Python compares the two numbers, and says whose they are."""
    claim = write_claim(phrasing, cited, compared)
    assert claim.text == text
    assert check_claim(claim, compared, "A question") == []


@pytest.mark.parametrize(("cited", "phrasing"), [(BOSNIA, "highest"), (BOSNIA, "rank"), (AVERAGE, "rank"), (MEN, "highest"), (MEN, "against_opponents")])
def test_a_comparison_that_does_not_hold_has_no_sentence(compared, cited, phrasing):
    """Canada pressed more against Switzerland than against Bosnia, and an average has no rank."""
    claim = write_claim(phrasing, cited, compared)
    assert any(FIXED_ONLY in problem for problem in check_claim(claim, compared, "A question"))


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
    assert any(FIXED_ONLY in problem for problem in problems), problems


# --- Comparisons about goals ---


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
    assert any(FIXED_ONLY in problem for problem in problems), problems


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
    """The rule holds even for a sentence that someone put in the library, filed under the women or under both teams."""
    reported = f"It was reported: {text}"
    [cited] = ids
    offered = {cited: _offer(library[cited], text, reported)}
    assert any('"reported"' in problem for problem in check_claim(Claim(text, (cited,)), offered, "A question"))
    assert check_claim(Claim(reported, (cited,)), offered, "A question") == []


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
    [cited] = ids
    assert check_claim(Claim(text, (cited,)), {cited: _offer(library[cited], text)}, "A question") == []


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
    cited = "cbc-paris-2024-01"
    problems = check_claim(Claim(text, (cited,)), {cited: _offer(library[cited], text)}, "A question")
    assert any("Paris 2024, before Casey Stoney" in problem for problem in problems), problems


def test_paris_result_with_its_context_passes(library):
    """The same result passes once it says when it was."""
    text = f"{PARIS} won every group match, then lost to Germany on penalties."
    cited = "cbc-paris-2024-01"
    assert check_claim(Claim(text, (cited,)), {cited: _offer(library[cited], text)}, "A question") == []


# --- Every sentence Python can write ---


def _all_facts(tools):
    """Every fact and goal the lookups can return."""
    calls = [{"tool": "get_goal", "goal_id": goal} for goal in (None, *tools.menu()["goals"])]
    for team in TEAM_SETS:
        for metric_id in tools.metrics:
            calls.append({"tool": "rank_metric", "team": team, "metric_id": metric_id})
            calls += [
                {"tool": "get_metric", "team": team, "metric_id": metric_id, "match_id": match}
                for match in (None, "each", "2026-M027-CAN-QAT")
            ]
    for call in calls:
        try:
            yield from tools.run(call)
        except (ToolError, ExportError):
            # Not measured for this team, or the fixtures hold too few men's teams to rank.
            continue


def test_every_sentence_passes_and_agrees_with_its_fact(tools):
    """Each one is short enough, holds only its fact's numbers, and compares Canada's with the opponents' the right way round."""
    assert set(METRIC_WORDS) == set(tools.metrics)
    relations = set()
    count = 0
    for item in _all_facts(tools):
        assert item.sentences, item.id
        for phrasing, text in item.sentences:
            count += 1
            assert check_claim(Claim(text, (item.id,)), {item.id: item}, "A question") == [], text
            if item.kind == "fact":
                assert ("Canada's women" in text) == (item.team_set == "women")
                assert METRIC_WORDS[item.metric_id].split("{")[0].strip() in text
            if phrasing == "against_opponents":
                own, other = (reading.value for reading in item.readings[:2])
                relation = "above" if own > other else "below" if own < other else "the same as"
                relations.add(relation)
                assert f"{relation} their opponents' {round(other, 2):g}" in text
                assert re.search(rf"(?<![\d.]){re.escape(f'{round(own, 2):g}')}(?![\d.]*\d)", text.split(" their opponents'")[0])
            if phrasing in ("highest", "lowest"):
                assert phrasing in item.standing
    assert count > 500
    assert relations == {"above", "below", "the same as"}


def _needs_the_note(sentence):
    """Say whether a sentence rests on several matches: an average, a rank, a highest or a lowest."""
    return re.search(r"\bon average\b|\bof \d+ teams\b|\bmatches\b", sentence) is not None


def test_every_mens_average_names_the_match_it_leaves_out(tools):
    """In the sentence, in the label beside it and in the text the judge reads. The women's leave no match out."""
    noted = set()
    for item in _all_facts(tools):
        if item.kind != "fact":
            continue
        for name, text in item.sentences:
            assert (NO_QATAR in text) == (item.team_set == "men" and _needs_the_note(text)), text
            if NO_QATAR in text:
                noted.add(name)
                assert NO_QATAR in item.text or "Canada v Qatar is left out" in item.text, item.text
        assert (NO_QATAR in item.label) == (item.team_set == "men" and item.id.endswith((":average", ":rank"))), item.label
    assert noted == {"number", "against_opponents", "highest", "lowest"}
    # The fixtures can't rank the men, so every metric's sentences are written here.
    for metric_id, (_, unit) in tools.metrics.items():
        for team, team_set in TEAM_SETS.items():
            written = average_sentences(team_set, metric_id, unit, 2.5, 4, 1.5, 3)
            assert [name for name, _ in written] == ["number", "against_opponents", "rank"]
            assert {NO_QATAR in text for _, text in written} == {team == "men"}


@pytest.mark.parametrize(
    ("cited", "name", "right", "wrong"),
    [
        (MEN, "rank", f", {NO_QATAR}", ""),
        (MEN, "rank", "Qatar", "Morocco"),
        (MEN, "number", "without", "with"),
        (AVERAGE, "number", f", {NO_QATAR}", ""),
        (SWITZERLAND, "highest", f", {NO_QATAR}", ""),
        (WOMEN, "rank", "four matches", f"four matches, {NO_QATAR}"),
    ],
)
def test_a_wrong_note_is_blocked(compared, cited, name, right, wrong):
    """A note that is missing, names another match or stands in a women's sentence does not pass."""
    claim = write_claim(name, cited, compared)
    changed = replace(claim, text=claim.text.replace(right, wrong))
    assert changed != claim
    assert check_claim(claim, compared, "A question") == []
    assert any(FIXED_ONLY in problem for problem in check_claim(changed, compared, "A question"))


# --- Every sentence the library offers ---

PICKABLE = [(item.passage_id, f"s{number}", text) for item in read_passages() for number, text in enumerate(item.sentences, 1)]
# What no passage may give: an amount, a share, a rank, or Canada held against other teams. A guard for the next edit, not a proof.
STATISTIC = re.compile(
    r"\b(?:most(?! part\b)|least|best|worst|better|worse|highest(?! (?:level|one)\b)|lowest|top|leads? (?:all|every|the (?:world|tournament|teams))|led(?! Canada's)|ranks?|ranked|than|average"
    r"|per cent|percent|(?<!first )(?<!second )half of|majority|twice|every other|any other|other (?:teams|sides)|no other|as (?!far as|quickly as)\w+ as)\b|%",
    re.IGNORECASE,
)


def test_every_library_sentence_passes(library):
    """Each is short enough and keeps the wording rules. None is offered twice."""
    assert len(PICKABLE) > 100
    assert len({text for *_, text in PICKABLE}) == len(PICKABLE)
    for cited, name, text in PICKABLE:
        claim = write_claim(name, cited, library)
        assert claim == Claim(text, (cited,))
        assert check_claim(claim, library, "A question") == [], text


def test_no_library_sentence_gives_a_statistic():
    """The only digits are years and formations."""
    for *_, text in PICKABLE:
        assert not re.search(r"\d", re.sub(r"\b20\d\d\b|\b\d(?:-\d){2,3}\b", "", text)), text
        # Only the saved quotes are left out. load_sources checks that no other words are quoted.
        found = STATISTIC.search(re.sub(r'"[^"]*"', "", text))
        # Tyler's own words about a pressing trap, and not about Canada.
        assert not found or (found[0], text[:15]) == ("least", "A pressing trap"), (found, text)


def test_every_library_sentence_stands_alone():
    """It starts with a name or a noun, and says which Canada team a team sentence is about."""
    for _, _, text in PICKABLE:
        assert not re.match(r"(?:He|She|It|They|This|That|These|Those|His|Her|Their|Its|But|And|Also)\b", text), text
        assert text.endswith((".", '."')), text
        if re.search(r"\b(?:wo)?men\b", text):
            assert re.search(r"\bCanad|Marsch\b", text), text


@pytest.mark.parametrize(("cited", "name", "text"), PICKABLE, ids=[f"{cited}:{name}" for cited, name, _ in PICKABLE])
def test_a_picked_sentence_is_shown_as_it_stands(tools, library, tmp_path, cited, name, text):
    """The whole path, from the pick to the saved answer."""
    record, _ = _run(tools, [library[cited]], [{"evidence_id": cited, "sentence": name}], tmp_path)
    assert (record["status"], record["claims"]) == ("answered", [{"text": text, "evidence_ids": [cited]}]), record["attempts"][0]


# --- An adversarial set, with a judge that approves everything ---

ADVERSARIAL = yaml.safe_load((Path(__file__).parent / "fixtures/ask/adversarial.yaml").read_text(encoding="utf-8"))
CONFIG = load_config()
FALSE_CLAIMS = [
    text
    for name in ("quoted_by_the_checks", "rewordings", "second_round", "third_round", "fourth_round")
    for text in ADVERSARIAL[name]
]
MEN_ARTICLES = ["tsn-marsch-vision-02", "espn-copa-2024-01", "fox-morocco-2026-01", "mls-world-cup-exit-01", "si-what-if-01"]
# The passages that the third build's check cited when it found false claims that passed.
CITED_BY_THE_CHECK = ["tsn-style-04", "tsn-marsch-vision-01"]


class FixedTools(Tools):
    """Returns the same evidence for every plan, and an empty menu."""

    def __init__(self, tools, found):
        self.paths, self.library, self.metrics, self.found = tools.paths, tools.library, tools.metrics, found

    def menu(self):
        return {}

    def run(self, call):
        return self.found


def _run(tools, found, picks, cache_dir, missing=None):
    """Answer one question whose drafts always pick these, the first as the main claim. The judge approves everything."""
    asked = []

    def send(request):
        asked.append(request.step.name)
        lookup = dict.fromkeys(("query", "team", "principle", "metric_id", "match_id", "goal_id")) | {"tool": "list_gaps"}
        main, *others = picks or [None]
        status = "answered" if main else "not_measured"
        content = {
            "plan": {"lookups": [lookup]},
            "draft": {"status": status, "main_claim": main, "other_claims": others, "missing": missing},
            "judge": {"supported": True, "problem": None, "reason": "Fine."},
        }[request.step.name]
        return Reply(json.dumps(content), "end_turn", 1, 1)

    answerer = Answerer(FixedTools(tools, found), ModelCaller(CONFIG, send, cache_dir), cache_dir)
    return answerer.answer(Question("q", "evidence", False, False, "How does Canada press?", "")), asked


@pytest.fixture(scope="module")
def tempting(tools, compared):
    """Facts that hold the numbers in the false claims: high press, goals and Davies's goal."""
    return [*(compared[key] for key in (MEN, BOSNIA, DAVIES)), *tools.get_metric("men", "key.goals", "2026-M090-CAN-MAR")]


@pytest.mark.parametrize("text", FALSE_CLAIMS + [claim["text"] for claim in ADVERSARIAL["true_in_a_models_words"]])
def test_a_models_text_never_becomes_an_answer(tools, tempting, library, tmp_path, text):
    """A draft puts its text in every field it has, on facts and on articles. None of it reaches the judge or the page."""
    found = tempting + [library[key] for key in MEN_ARTICLES + CITED_BY_THE_CHECK]
    picks = [{"evidence_id": item.id, "sentence": text} for item in found] + [{"evidence_id": text, "sentence": "s1"}]
    for start in range(0, len(picks), 4):
        record, asked = _run(tools, found, picks[start : start + 4], tmp_path / str(start))
        assert (record["status"], record["claims"]) == ("not_measured", [])
        assert all(claim["problems"] and not claim["text"] for claim in record["attempts"][0]["claims"]), record["attempts"][0]
        assert "judge" not in asked
    record, _ = _run(tools, found, [], tmp_path / "missing", missing=text)
    assert record["missing"] in REASONS.values()


@pytest.mark.parametrize("text", FALSE_CLAIMS)
def test_false_claims_are_blocked_as_claims(tempting, library, text):
    """Even if one got past the draft, the check blocks it on any citation, and the number score counts it."""
    evidence = {item.id: item for item in tempting} | library
    citations = [(key,) for key in evidence] + [tuple(MEN_ARTICLES), (MEN, *MEN_ARTICLES), tuple(CITED_BY_THE_CHECK)]
    for ids in citations:
        assert any(FIXED_ONLY in problem for problem in check_claim(Claim(text, ids), evidence, "A question")), ids
        assert number_problems(text, [evidence[key] for key in ids])[0]


def test_no_sentence_on_offer_is_a_false_claim(tools):
    """Neither the library nor Python offers one of them, whatever its capitals."""
    offered = {text.lower() for *_, text in PICKABLE} | {text.lower() for item in _all_facts(tools) for _, text in item.sentences}
    assert not offered & {text.lower() for text in FALSE_CLAIMS}


def test_passages_give_no_number_even_word_for_word():
    """A rank in an article stays out, also when it is copied or quoted. Only what the library lists can be shown."""
    passage = _passage("web", 'Canada ranked first. Canada led all teams. Marsch: "We were first of 48 teams"')
    for text in ("Canada ranked first.", "Canada led all teams.", 'The article says "Canada led all teams".', 'Marsch said "We were first of 48 teams".'):
        assert check_claim(Claim(text, ("web",)), {"web": passage}, "A question"), text
    # A number that the library lists by mistake is still not in any fact.
    listed = "Canada was 1st of 48 teams."
    assert any("rank" in problem for problem in check_claim(Claim(listed, ("web",)), {"web": _offer(passage, listed)}, "A question"))


def test_men_and_women_passages_are_not_swapped(library):
    """An article about one team can't support a claim about the other, even if the library lists it."""
    text, cited = "Marsch wants the women to press.", "tsn-marsch-vision-02"
    problems = check_claim(Claim(text, (cited,)), {cited: _offer(library[cited], text)}, "A question")
    assert problems == ["The passage is about the other team"]


def test_notes_are_offered_in_tylers_words():
    """A few sentences stand alone in the notes. The rest is only searchable."""
    notes = [item for item in read_passages() if item.url.startswith(NOTES_URL)]
    assert sum(len(item.sentences) for item in notes) == 3
