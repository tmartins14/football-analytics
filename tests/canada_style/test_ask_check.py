"""Tests for the lookups and for the checks that code runs on each claim."""

import json
import re
from pathlib import Path

import pytest
import yaml

from ai.canada_style.ask.answer import Answerer, Question
from ai.canada_style.ask.check import Claim, _quote_problems, check_claim, number_problems, word_problems, write_claim
from ai.canada_style.ask.index import Library, Passage, read_passages
from ai.canada_style.ask.model_calls import ModelCaller, Reply, load_config
from ai.canada_style.ask.tools import (
    METRIC_WORDS,
    PHRASINGS,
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

HIGH_PRESS = "phase.out_of_possession.high_press"
WOMEN = f"women:{HIGH_PRESS}:rank"
MEN = "men:rank"
SHAPE = "women:shape.mid.length_m:average"
CORNERS = "men:set_play.summary.total_corners:2026-M090-CAN-MAR"
DAVIES = "goal:3857281-1"
PARIS = "At Paris 2024, before Casey Stoney, the women"


def _passage(passage_id, text, team="men", date="2025-01-01", publisher="TSN"):
    return passage_evidence(
        Passage(passage_id, passage_id, "Title", "", text, "https://example.com", publisher, date, team, "press", None)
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
        sentences=average_sentences(TEAM_SETS["men"], HIGH_PRESS, "%", 7.25, 4, None, 5),
    )
    found = [
        men,
        *tools.rank_metric("women", HIGH_PRESS),
        *tools.get_metric("women", "shape.mid.length_m"),
        *tools.get_metric("men", "set_play.summary.total_corners", "2026-M090-CAN-MAR"),
        *tools.get_goal("3857281-1"),
        *tools.get_goal(),
        _passage("marsch", "Marsch wants more pressing. In 90% of matches the team runs more."),
        _passage("espn", "A compact 4-2-3-1 that presses selectively.", team="women", date="2026-12-11", publisher="ESPN"),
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
DAVIES_GOAL = "Alphonso Davies's goal against Croatia at the 2022 World Cup"


@pytest.mark.parametrize(
    ("cited", "phrasing", "text"),
    [
        (MEN, "number", f"{AT_WORLD_CUP} spent 7.25% of their time without the ball in a high press on average over four matches."),
        (MEN, "rank", f"{AT_WORLD_CUP} spent 7.25% of their time without the ball in a high press on average, 5th of 48 teams over four matches."),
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
    claim = write_claim(phrasing, None, [cited], evidence)
    assert claim == Claim(text, (cited,))
    assert check_claim(claim, evidence, "A question") == []


@pytest.mark.parametrize(
    ("text", "ids"),
    [
        ("Marsch wants more pressing.", ["marsch"]),
        ("ESPN reported a compact 4-2-3-1 that presses selectively.", ["espn"]),
        ('The coach "wants more pressing".', ["marsch"]),
    ],
)
def test_supported_passage_claims_pass(evidence, text, ids):
    """Formations and quotes are read correctly, and a wish for more is not a comparison."""
    assert check_claim(Claim(text, tuple(ids)), evidence, "A question") == []


@pytest.mark.parametrize(
    ("text", "ids"),
    [
        ("The men spent 7.25% of the time in a high press, 5th of 48 teams over four matches.", [MEN]),
        ("The men spent more time in a high press than most teams, over four matches.", [MEN]),
        ("Canada won 11 corners against Morocco.", [CORNERS]),
        ("Buchanan's cross was the biggest swing before Davies's first-minute goal, and took four opponents out.", [DAVIES]),
        ("Most of the goals started from a throw-in, corner or free kick, between 2022 and 2024.", ["goal:starts"]),
    ],
)
def test_a_models_own_words_about_a_fact_are_blocked_even_if_true(evidence, text, ids):
    """Code can't tell them from a false claim with the same numbers."""
    assert any("uses one of its sentences" in problem for problem in check_claim(Claim(text, tuple(ids)), evidence, "A question"))


# --- Claims that are blocked ---

FIXED_ONLY = "uses one of its sentences"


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
        ("Marsch wants a deeper line.", ["marsch"], 'about a passage: "deeper"'),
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


PRESSED = f"{AT_WORLD_CUP} spent {{}} of their time without the ball in a high press"


@pytest.mark.parametrize(
    ("cited", "phrasing", "text"),
    [
        (BOSNIA, "against_opponents", f"{PRESSED.format('6%')} against Bosnia and Herzegovina, above their opponents' 2%."),
        (SWITZERLAND, "highest", f"{PRESSED.format('10%')} against Switzerland, their highest in the four matches that count."),
        (AVERAGE, "against_opponents", f"{PRESSED.format('7.25%')} on average over four matches, above their opponents' 2.75%."),
        (CORNERS, "against_opponents", f"{AT_WORLD_CUP} had 11 corners against Morocco, above their opponents' 1."),
    ],
)
def test_true_comparisons_are_offered(compared, cited, phrasing, text):
    """Python compares the two numbers, and says whose they are."""
    claim = write_claim(phrasing, None, [cited], compared)
    assert claim.text == text
    assert check_claim(claim, compared, "A question") == []


@pytest.mark.parametrize(("cited", "phrasing"), [(BOSNIA, "highest"), (BOSNIA, "rank"), (AVERAGE, "rank"), (MEN, "highest"), (MEN, "against_opponents")])
def test_a_comparison_that_does_not_hold_has_no_sentence(compared, cited, phrasing):
    """Canada pressed more against Switzerland than against Bosnia, and an average has no rank."""
    claim = write_claim(phrasing, "Canada led everyone.", [cited], compared)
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
            assert phrasing in PHRASINGS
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


# --- An adversarial set, with a judge that approves everything ---

ADVERSARIAL = yaml.safe_load((Path(__file__).parent / "fixtures/ask/adversarial.yaml").read_text(encoding="utf-8"))
CONFIG = load_config()
FALSE_CLAIMS = [text for name in ("quoted_by_the_checks", "rewordings", "second_round", "third_round") for text in ADVERSARIAL[name]]
# Articles about the men alone, so that no other rule can block a claim first.
MEN_ARTICLES = ["tsn-marsch-vision-02", "espn-copa-2024-01", "fox-morocco-2026-01", "mls-world-cup-exit-01", "si-what-if-01"]


class FixedTools(Tools):
    """Returns the same evidence for every plan, and an empty menu."""

    def __init__(self, tools, found):
        self.paths, self.library, self.metrics, self.found = tools.paths, tools.library, tools.metrics, found

    def menu(self):
        return {}

    def run(self, call):
        return self.found


def _run(tools, found, claims, cache_dir):
    """Answer one question whose drafts are always these claims, and whose judge approves everything."""
    asked = []

    def send(request):
        asked.append(request.step.name)
        lookup = dict.fromkeys(("query", "team", "principle", "metric_id", "match_id", "goal_id")) | {"tool": "list_gaps"}
        content = {
            "plan": {"lookups": [lookup]},
            "draft": {"status": "answered", "claims": claims, "missing": None},
            "judge": {"supported": True, "problem": None, "reason": "Fine."},
        }[request.step.name]
        return Reply(json.dumps(content), "end_turn", 1, 1)

    answerer = Answerer(FixedTools(tools, found), ModelCaller(CONFIG, send, cache_dir), cache_dir)
    return answerer.answer(Question("q", "evidence", False, False, "How does Canada press?", "")), asked


@pytest.fixture(scope="module")
def tempting(tools, compared):
    """Facts that hold the numbers in the false claims: high press, goals and Davies's goal."""
    return [*(compared[key] for key in (MEN, BOSNIA, DAVIES)), *tools.get_metric("men", "key.goals", "2026-M090-CAN-MAR")]


@pytest.mark.parametrize("text", FALSE_CLAIMS)
def test_false_claims_never_reach_the_judge(tools, tempting, library, tmp_path, text):
    """Each is tried on facts that hold its numbers, on articles, and on both together."""
    found = tempting + [library[key] for key in MEN_ARTICLES]
    citations = [[item.id] for item in tempting] + [MEN_ARTICLES, [MEN, *MEN_ARTICLES]]
    # "receiver" exists for none of these facts, so the model's own words stay in the claim.
    drafts = [{"phrasing": name, "text": text, "evidence_ids": ids} for ids in citations for name in ("passage", "receiver")]
    for start in range(0, len(drafts), 4):
        record, asked = _run(tools, found, drafts[start : start + 4], tmp_path / str(start))
        assert (record["status"], record["claims"]) == ("not_measured", [])
        assert all(claim["problems"] for claim in record["attempts"][0]["claims"]), record["attempts"][0]
        assert "judge" not in asked


@pytest.fixture(scope="module")
def articles(library):
    """Every article in the library. Tyler's notes are left out."""
    return [item for item in library.values() if "github.com/tmartins14" not in item.url]


@pytest.mark.parametrize("text", FALSE_CLAIMS)
def test_false_claims_fail_on_their_words(articles, text):
    """Even with every article cited at once, and no help from the rules on "reported" and Paris 2024."""
    problems, unquoted = _quote_problems(text, articles)
    assert problems + word_problems(unquoted, articles) + number_problems(text, articles)[0]


@pytest.mark.parametrize("claim", ADVERSARIAL["true_from_passages"], ids=lambda claim: claim["cite"])
def test_true_claims_from_articles_are_saved(tools, library, tmp_path, claim):
    """The default block leaves room for what the coaches want and what a term means."""
    draft = {"phrasing": "passage", "text": claim["text"], "evidence_ids": [claim["cite"]]}
    record, _ = _run(tools, [library[claim["cite"]]], [draft], tmp_path)
    assert (record["status"], [item["text"] for item in record["claims"]]) == ("answered", [claim["text"]]), record["attempts"][0]


def test_the_prompt_offers_only_phrasings_that_pass():
    """The draft is told what is allowed, so the list in its prompt has to agree with the code."""
    prompt = CONFIG.steps["draft"].prompt
    listed = prompt[prompt.index("These phrasings are also allowed") : prompt.index('- "More", "greater"')]
    phrases = re.findall(r'"([^"]+)"', " ".join(listed.split()))
    assert len(phrases) > 30
    passage = _passage("any", "Casey Stoney and Jesse Marsch.")
    assert {phrase: word_problems(phrase, [passage]) for phrase in phrases if word_problems(phrase, [passage])} == {}


def test_passages_give_no_number_even_word_for_word():
    """A rank in an article stays out, also when it is copied or quoted."""
    passage = _passage("web", 'Canada ranked first. Canada led all teams. Marsch: "We were first of 48 teams"')
    for text in ("Canada ranked first.", "Canada led all teams.", 'The article says "Canada led all teams".', 'Marsch said "We were first of 48 teams".'):
        assert check_claim(Claim(text, ("web",)), {"web": passage}, "A question"), text


def test_men_and_women_passages_are_not_swapped(library):
    """An article about one team can't support a claim about the other."""
    problems = check_claim(Claim("Marsch wants the women to press.", ("tsn-marsch-vision-02",)), library, "A question")
    assert "The passage is about the other team" in problems
