"""check — decides whether a drafted claim may be published.

Two gates. Code first, in one of two ways:

- A claim about a fact or a goal is one of the sentences that `tools.py` wrote for it. The
  draft only names the sentence, so a wrong number, team, metric or rank can't be written.
- A claim that rests on passages is free text, and every word has to be one that is known to
  state no number, rank, order or comparison. A word nobody reviewed is blocked. A few fixed
  phrasings are allowed on top, such as "wants more possession" or "lost to Germany", and
  each is checked against the passage.

Then a second model, which sees only the claim and its evidence, checks it again.

The number check is adapted from Matchproof's `reconcile.py`, and the judge's prompt
from its `judge.v3.md` (github.com/tmartins14/matchproof, MIT, Copyright (c) 2026
Tyler Martins).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from ai.canada_style.ask.tools import Evidence, match_gaps

MAX_CLAIM_LENGTH = 280

_UNITS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
          "seventeen eighteen nineteen").split()  # fmt: skip
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_ORDINALS = ("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth "
             "fifteenth sixteenth seventeenth eighteenth nineteenth twentieth").split()  # fmt: skip
_NUMBER_WORDS = re.compile(
    rf"\b(?:(?P<tens>{'|'.join(_TENS)})(?:[- ](?P<ones>{'|'.join(_UNITS[1:10])}))?|(?P<unit>{'|'.join(_UNITS[2:])}|zero))\b"
)
# "one" is usually not a count, so it is read as 1 only before something countable.
_ONE = re.compile(r"\bone(?= (?:match|game|goal|corner|player|opponent|team|of \d|%))")
# The same goes for "first half" and "second ball". "Final third" is a part of the pitch.
_ORDINAL_WORDS = re.compile(
    r"\b(?:(?P<early>first|second)(?=[- ](?:of|out of|among|highest|lowest|most|minute)\b)"
    rf"|(?<!final )(?<!middle )(?<!defensive )(?<!attacking )(?P<late>{'|'.join(_ORDINALS[2:])}))\b"
)

_FORMATION = re.compile(r"\b\d(?:-\d){2,3}\b")
_YEAR = re.compile(r"\b(?:19|20)\d\d\b")
_MINUTE = re.compile(r"\b(\d+)(?:st|nd|rd|th)[- ]minute\b|\bminute (\d+)\b|\b(\d+)'(?!\w)")
_RANK = re.compile(
    r"\b(\d+)(?:st|nd|rd|th)\b(?:[- ](highest|most|lowest|fewest|least))?"
    r"(?:,? (?:out of|of|among)(?: the)? (\d+)\b(?: teams?| sides?)?)?"
)
_MATCHES = re.compile(r"\b(\d+) (?:(?:world cup|olympic|group|tournament|counted|paris|of its|of their|of the) +){0,2}(?:matches|match|games?)\b")
_TEAMS = re.compile(r"\b(\d+) (?:teams|sides|nations)\b")
_NUMBER = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(?: ?(%|metres?\b|meters?\b|m\b|yards?\b|km\b|seconds?\b(?! balls?\b)|s\b))?")
_UNIT_NAMES = {"metre": "m", "meter": "m", "m": "m", "yard": "yards", "km": "km", "second": "s", "s": "s", "%": "%"}

# --- What a passage claim may say ---

# Words that state no number, rank, order or comparison, in any sense they have in a sentence about soccer.
# Anything else is blocked. Before adding a word, try to write a ranking with it: "passes", "clear", "leads",
# "near", "up" and "ideal" all failed that test.
PLAIN_WORDS = frozenset(
    """
    a an the this that these those it its he she they his her their them him who which what when where how
    and or of in on at to from for with by into across around between during towards is are was were be been being
    has have had will would should can could may must does do did also if back inside outside own way ways together

    says said say describes described describe calls called call asks asked ask asking wants want wanted thinks thought
    believes believe argues argued praised told report reports reported reportedly article articles writer writers analyst
    analysts review according defines define means mean pointed noted notes sees see saw accepted admitted
    urged warned warns plan plans planned aim aims intends hopes hope expects expected values favours favour likes proud

    canada canadian canadians men women boys girls youth senior national team teams side sides squad squads player players coach
    coaches coaching staff opponent opponents defender defenders defence defending defend defends defensive midfield midfielder
    midfielders forward forwards striker strikers attacker attackers winger wingers goalkeeper outfield sporting director
    federation programme country football soccer sport specialist

    ball possession pitch centre wing wings flank flanks box area space spaces gap gaps room line lines block blocks mid shape
    formation structure system style identity philosophy principle principles idea ideas approach role roles job jobs unit units
    width length height press presses pressed pressing pressure counter counters attack attacks attacked attacking build
    transition transitions tempo pace speed intensity aggression power energy initiative commitment organisation composure rhythm
    variety practice training session sessions chance chances shots crosses finishing passing pass corners reaction reactions
    hunt sprint sprints running moment moments problem

    quick quickly fast direct vertical compact tight narrow wide calm dangerous short long dynamic tactical
    technical physical athletic young patient aggressive intense aggressor shared selectively straight immediately missing missed
    wasted

    play plays played playing keep keeps keeping kept hold holds holding stay stays staying stayed protect protects protecting
    move moves moved moving start starts started starting stretch stretches go goes going went recover recovers
    recovering recovered regain regains regaining regained drop drops dropping wait waits waiting guard guards guarding steer
    steers take takes taking use uses used using create creates created creating work works worked working apply applies fail
    fails receive receives share shares measures measured ignore ignored break breaks breaking trigger triggers pick
    picks choose chooses chose need needs needed appoint appointed requires develop
    """.split()
)
# Names count only if a cited passage has them.
OPPONENTS = frozenset("argentina belgium colombia denmark germany jamaica mexico morocco venezuela".split())
NAMES = frozenset(
    """
    marsch jesse stoney casey heiner møller kenneth priestman bev spence andy blue kevin alphonso davies alistair johnston
    jonathan david niko sigur espn tsn fifa cbc concacaf fox mlssoccer.com equalizer fa houston january february march april
    may june july august september october november december
    """.split()
)
SPEAKERS = frozenset("marsch stoney møller priestman spence blue davies johnston".split())

# Names of several words, and competitions. A team takes part "at" a competition, and does not "take" it.
_LONG_NAMES = re.compile(
    r"\b(?:canadian premier league|elite soccer|total football analysis|sports illustrated|(?:cbc|fox) sports"
    r"|inside world football|red bull)\b"
)
_COMPETITIONS = re.compile(
    r"\b(?:at|in|during|for) (?:the )?(?:\d{4} )?(?:(?:wo)?men's )?(?P<name>world cup|(?:concacaf )?w championship|copa américa|olympics|paris|tokyo)\b"
)

# Phrasings that hold a word which is blocked on its own.
_PHRASES = re.compile(
    r"""\b(?:
    high(?:-|\ )(?:press(?:es|ing)?|blocks?|line|tempo) | press(?:es|ing)?\ high(?:\ up\ the\ pitch)? | low(?:-|\ )blocks?
    | final\ third(?!\ (?:for|of)) | full(?:-|\ )backs? | back\ to\ front | free(?:-|\ )kicks? | set(?:-|\ )pieces? | head\ coach | penalty\ area
    | full\ commitment | lack\ of\ goals | optimal\ width | chases?\ the\ ball
    | up\ the\ pitch | build(?:s|ing)?(?:-|\ )up | down\ the\ (?:wings?|flanks?) | out\ wide | through\ the\ (?:centre|middle|lines)
    | without\ (?:the\ ball|possession)
    | (?:win|wins|winning|lose|loses|losing)\ (?:the\ ball(?:\ back)?|possession) | ball\ is\ (?:won|lost)
    | after\ (?:winning|losing|regaining|recovering)\ (?:the\ ball|possession) | straight\ after\ (?:it|the\ ball)
    | near\ (?:the\ )?(?:opponent's|opponents'|own)\ goal | own\ goal\ line | near\ each\ other | close\ together
    | past\ (?:the\ )?opponents'\ lines
    | before\ (?:casey\ )?stoney | under\ (?:casey\ |jesse\ |bev\ )?(?:stoney|marsch|priestman)
    | one\ (?:national\ |football\ |playing\ |shared\ )?(?:style|identity|philosophy|plan)
    | both\ (?:national\ )?teams | (?:every|all|all\ its|all\ the)\ national\ teams?
    | as\ (?:reported|an?|the\ attack\ requires)
    )(?![\w-])""",
    re.VERBOSE,
)
# "The team of the World Cup" and "the pressing team at the World Cup" single out one team.
_ONE_OF_ALL = re.compile(
    r"\bof (?:the |a )?(?:\d{4} )?(?:world|cup|tournament|copa|olympics?|w championship)\b"
    r"|\bthe (?:[\w-]+ )*?(?:team|side) (?:at|in|of|for) (?:the )?(?:\d{4} )?(?:world|copa|olympics?|paris|tokyo|w championship)\b"
)
# Plain words can still set Canada beside other teams, or call it the one that all are measured by:
# "opponents press with the intensity of Canada", "Canada is fast and opponents calm", "Canada was the pressing team".
_BESIDE_OTHERS = re.compile(
    r"\b(?:opponents?|teams|sides|squads|(?:every|all) national teams?)\b.*\bcanada\b"
    r"|\b(?:canada|men|women|team)\b.*\band (?:the |its |their )?(?:opponents?|teams|sides|squads)\b(?!')"
    r"|\b(?:of|for) (?:the |its |their )?(?:opponents|teams|sides|squads)\b(?!')"
    r"|\bfor an? (?:[\w-]+ )*?(?:team|side|squad)\b"
    r"|\b(?:canada|men|women|team|press|pressing|pace|intensity) (?:is|was|are|were) the\b"
)
# A wish for more of something, which is not a comparison with anyone. "Than" and "and has" end it.
_WISH = re.compile(
    r"\b(?:wants?|wanted|ask(?:s|ed|ing) for)(?: (?:to|the|a|(?:wo)?men(?:'s)?|canada(?:'s)?|teams?|players|his|her|its|them|national|have|play|press"
    r"|attack|keep|hold|control|ball|possession))* (?P<first>more|greater|less|fewer)\b(?: [\w-]+ and (?P<second>more|greater|less|fewer)\b)?"
    r"(?! of\b)"
)
# Results, which have to stand in a cited passage word for word, with Canada as the team they are about.
_RESULT = re.compile(
    r"(?P<verb>\b(?:canada|(?:wo)?men|team|then) )?"
    r"(?P<noun>\b(?:after|in|since) (?:the|a|their|canada's) )?"
    r"\b(?P<result>won every group match|won the (?:\d{4} )?w championship|lost to \w+(?: on penalties)?|(?:loss to|win over|draw with) \w+)\b"
)

_CAUSES = re.compile(
    r"\b(?:because|due to|owing to|thanks to|caus(?:e|es|ed|ing)|led to|leads to|leading to|result(?:s|ed|ing)? in|as a result"
    r"|so that|therefore|which is why|explains?|meant that|means that)\b|, so\b"
)
_PARIS = re.compile(r"\bparis\b|\b2024 (?:summer )?olympic|\bolympics?(?: games)?(?: in| of)? 2024\b")
# Words that put the women's team in a claim, by name or as one of several teams.
_BOTH_TEAMS = re.compile(
    r"\b(?:women|woman|girls|(?:can)?wnt|stoney|she|her|genders|teams|sides|squads|(?:every|each) (?:\w+ ){0,2}(?:team|side|squad))\b"
)


@dataclass(frozen=True)
class Claim:
    """One drafted sentence and the IDs it rests on."""

    text: str
    evidence_ids: tuple[str, ...]


def _plain(text: str) -> str:
    """Lower the case, straighten quotes, and write number words as digits."""
    text = text.lower().translate({0x2018: "'", 0x2019: "'", 0x2032: "'", 0x201C: '"', 0x201D: '"', 0x2011: "-"})
    text = re.sub(r"\bper ?cent\b", "%", text)

    def cardinal(match: re.Match) -> str:
        if match["tens"]:
            return str(20 + 10 * _TENS.index(match["tens"]) + (_UNITS.index(match["ones"]) if match["ones"] else 0))
        return str(_UNITS.index(match["unit"]))

    def ordinal_word(match: re.Match) -> str:
        return f"{_ORDINALS.index(match['early'] or match['late']) + 1}th"

    text = _NUMBER_WORDS.sub(cardinal, _ORDINAL_WORDS.sub(ordinal_word, text))
    return _ONE.sub("1", text)


def _is_measured(cited: Sequence[Evidence]) -> bool:
    """Say whether a claim rests on a fact or a goal, and not only on passages."""
    return any(item.kind != "passage" for item in cited)


def _is_fixed(text: str, cited: Sequence[Evidence]) -> bool:
    """Say whether a claim is a sentence that Python wrote for the one thing it cites."""
    return len(cited) == 1 and text in dict(cited[0].sentences).values()


def number_problems(text: str, cited: Sequence[Evidence]) -> tuple[list[str], int]:
    """Match every number in a claim to a reading of its evidence.

    This reads the finished sentence again and does not trust how it was made. It can't
    tell whose number it is, so a claim about a fact that is not a fixed sentence counts
    as one more number that does not match.

    Args:
        text: The claim.
        cited: The evidence it cites. Passages carry no readings.

    Returns:
        One reason per number that no fact holds, and how many numbers were checked.
    """
    problems: list[str] = []
    checked = 0
    sources = "\n".join(f"{item.label}\n{item.text}".lower() for item in cited)
    readings = [reading for item in cited for reading in item.readings]

    def check(holds: bool, what: str) -> str:
        nonlocal checked
        checked += 1
        if not holds:
            problems.append(f"{what} is not in the cited facts")
        return " "

    def has(kind: str, value: str) -> bool:
        return any(reading.kind == kind and reading.value == float(value) for reading in readings)

    def rank(match: re.Match) -> str:
        place, end, total = int(match[1]), match[2], match[3]
        for item in cited:
            held = {reading.kind: reading.value for reading in item.readings if reading.kind in ("rank", "teams")}
            if "rank" in held and total in (None, str(held["teams"])):
                from_top = held["teams"] - place + 1 if end in ("lowest", "fewest", "least") else place
                if held["rank"] == from_top:
                    return check(True, match[0])
        return check(False, f'The rank "{match[0].strip()}"')

    def number(match: re.Match) -> str:
        unit = _UNIT_NAMES[match[2].rstrip("s") or "s"] if match[2] else ""
        holds = any(
            reading.kind in ("value", "count")
            and reading.value == float(match[1])
            and ("" if reading.unit in ("count", "xG") else reading.unit) == unit
            for reading in readings
        )
        return check(holds, f'The number "{match[0].strip()}"')

    left = _plain(text)
    left = _FORMATION.sub(lambda match: check(match[0] in sources, f'The formation "{match[0]}"'), left)
    left = _YEAR.sub(lambda match: check(match[0] in sources, f'The year "{match[0]}"'), left)
    left = re.sub(" +", " ", left)
    left = _MINUTE.sub(lambda match: check(has("minute", match[1] or match[2] or match[3]), f'The minute "{match[0]}"'), left)
    left = _RANK.sub(rank, left)
    left = _MATCHES.sub(lambda match: check(has("matches", match[1]), f'The count "{match[0]}"'), left)
    left = _TEAMS.sub(lambda match: check(has("teams", match[1]), f'The count "{match[0]}"'), left)
    left = _NUMBER.sub(number, left)
    if stray := re.findall(r"\S*\d\S*", left):
        problems.extend(f'"{token}" could not be checked as a number' for token in stray)
        checked += len(stray)
    if _is_measured(cited) and not _is_fixed(text, cited):
        check(False, "The sentence")
    return problems, checked


def _straight(text: str) -> str:
    """Write every quotation mark and apostrophe the same way, in lower case."""
    return text.lower().translate({0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"', 0x2011: "-"})


def _quote_problems(text: str, cited: Sequence[Evidence]) -> tuple[list[str], str]:
    """Check quoted words against the passages.

    Returns the claim without the quotes that may say anything: a whole saved quote, when its
    speaker is the only one the claim names. Other quoted words stay, and are checked like the rest.
    """
    problems = []
    passages = "\n".join(_straight(item.text) for item in cited if item.kind == "passage")
    saved = {match[2].strip(" .,"): match[1] for match in re.finditer(r'(\w+): "([^"]+)"', passages)}
    left = _straight(text)
    named = SPEAKERS & set(re.findall(r"\w+", re.sub(r'"[^"]*"', " ", left)))
    for quote in re.findall(r'"([^"]+)"', left):
        words = quote.strip(" .,")
        if words not in passages:
            problems.append(f'The quote "{quote}" is not in the cited passages')
        elif named == {saved.get(words)}:
            left = left.replace(f'"{quote}"', " ")
    return problems, left.replace('"', " ")


def _same_result(text: str) -> str:
    """Write a result one way, so that a claim and a passage can be compared."""
    text = re.sub(r"\ball (?:its|their) group matches\b|\bevery group match\b", "every group match", text)
    return text.replace("concacaf w championship", "w championship")


def word_problems(text: str, cited: Sequence[Evidence]) -> list[str]:
    """Block every word that could state a number, a rank, an order or a comparison.

    Args:
        text: A claim that rests on passages, without the quotes that were already checked.
        cited: The passages it cites.

    Returns:
        One reason if any word is blocked, and one per phrasing the passages don't support.
    """
    sources = _same_result(_straight("\n".join(f"{item.label}\n{item.text}" for item in cited)))
    in_sources = set(re.findall(r"[\w.]+", sources)) | set(re.findall(r"\w+", sources))
    left = _same_result(_straight(text))
    named = set(re.findall(r"\b(?:wo)?men\b", left))
    problems = []
    if match := _ONE_OF_ALL.search(left):
        problems.append(f'"{match[0]}" singles out one team, and no passage can show that')
    if match := _BESIDE_OTHERS.search(left):
        problems.append(f'"{match[0]}" compares Canada with other teams')

    def result(match: re.Match) -> str:
        about_canada = (match["verb"] is None) != (match["noun"] is None) and "opponent" not in left
        # An article about the women says nothing about a result of the men.
        about = [_same_result(_straight(item.text)) for item in cited if not named or item.team_set in (*named, "both")]
        if about_canada and any(re.search(rf"\b{re.escape(match['result'])}\b", source) for source in about):
            return " "
        problems.append(f'The result "{match["result"]}" is not in the cited passages in these words, about Canada')
        return " "

    def wish(match: re.Match) -> str:
        words = [word for word in (match["first"], match["second"]) if word]
        # "Wants more possession and has it" is no longer only a wish.
        came_true = re.search(r"\b(?:has|had|have|is|was|are|were|took|takes)\b", left[match.end() :])
        return " " if not came_true and all(word in in_sources for word in words) else match[0]

    def name(match: re.Match) -> str:
        return " " if match[match.lastgroup or 0] in sources else match[0]

    left = _WISH.sub(wish, _RESULT.sub(result, left))
    left = _COMPETITIONS.sub(name, _LONG_NAMES.sub(name, left))
    left = _PHRASES.sub(" ", left)
    # Years and formations have been matched to the passage by the number check.
    left = _YEAR.sub(" ", _FORMATION.sub(" ", left))
    blocked = []
    previous = ""
    for token in left.split():
        word = re.sub(r"'s$|'$", "", token.strip(" .,;:!?()"))
        if word in OPPONENTS:
            known = word in in_sources and previous == "against"
        elif word in NAMES and word in in_sources:
            known = True
        else:
            known = all(
                part in PLAIN_WORDS or (part in NAMES and part in in_sources) for part in word.split("-") if word not in ("", "-", "–")
            )
        if not known:
            blocked.append(word)
        previous = word
    if blocked:
        listed = ", ".join(f'"{word}"' for word in dict.fromkeys(blocked))
        problems.append(f"Words that are not allowed in a claim about a passage: {listed}")
    return problems


def write_claim(phrasing: str, text: str | None, evidence_ids: Sequence[str], evidence: dict[str, Evidence]) -> Claim:
    """Turn a draft into a claim. For a fact or a goal, the sentence comes from Python.

    Args:
        phrasing: The name of a fixed sentence, or "passage" for free text.
        text: The model's words. Used only for a passage.
        evidence_ids: What the draft cites.
        evidence: Everything the plan gathered, by ID.

    Returns:
        The claim. If no such sentence exists, it holds the model's words, and check_claim blocks it.
    """
    if phrasing != "passage" and len(evidence_ids) == 1 and evidence_ids[0] in evidence:
        text = dict(evidence[evidence_ids[0]].sentences).get(phrasing, text)
    return Claim(text or "", tuple(evidence_ids))


def missing_holds(text: str) -> bool:
    """Say whether a drafted reason for not answering may be shown.

    Args:
        text: What the model says is missing.

    Returns:
        True if it only says what the evidence lacks, in words that state no number or comparison.
    """
    opening = re.match(
        r"(?:there is no (?:data|evidence|measure|information) (?:on|about|of|for)|the evidence does not (?:show|say|cover|describe)) ",
        _straight(text),
    )
    return opening is not None and not word_problems(text[opening.end() :], [])


def _about_paris(item: Evidence) -> bool:
    """Say whether evidence rests on Paris 2024, whatever kind it is."""
    return item.team_set != "men" and _PARIS.search(f"{item.label}\n{item.text}".lower()) is not None


def _wording_problems(text: str, cited: Sequence[Evidence], question: str) -> list[str]:
    """Check the project's wording rules."""
    plain = _plain(text)
    facts = [item for item in cited if item.kind == "fact"]
    team_sets = {item.team_set for item in facts}
    passage_teams = {item.team_set for item in cited if item.kind == "passage"}
    problems = []
    if match := _CAUSES.search(plain):
        problems.append(f'"{match[0].strip(", ")}" gives a cause, and the data never shows one')
    if any(item.id.endswith((":average", ":rank")) for item in facts) and not _MATCHES.search(_YEAR.sub("", plain).replace("  ", " ")):
        problems.append("A rank or an average needs the number of matches")
    if "women" in team_sets or _PARIS.search(plain) or any(_about_paris(item) for item in cited):
        if "paris 2024" not in plain or not re.search(r"\bbefore\b[^.]*\bstoney\b", plain):
            problems.append("Say that this is from Paris 2024, before Casey Stoney")
    about_women = any(item.reported or (item.covers_women and _BOTH_TEAMS.search(plain)) for item in cited)
    if about_women and not re.search(r"\breport", plain):
        problems.append('Say "reported", because this rests on an article about the 2026 women\'s team')
    if len(team_sets) > 1 or (facts and re.search(r"\bmen\b", plain) and re.search(r"\bwomen\b", plain)):
        problems.append("The men's and women's numbers can't be in one claim")
    named = set(re.findall(r"\b(?:wo)?men\b", plain))
    if passage_teams in ({"men"}, {"women"}) and named and not named & passage_teams:
        problems.append("The passage is about the other team")
    if facts and any(item.kind == "goal" for item in cited):
        problems.append("StatsBomb goals and FIFA numbers can't be in one claim")
    if any(item.kind != "passage" for item in cited):
        problems.extend(f"The question asks for something that is not measured: {gap.missing}" for gap in match_gaps(question))
    return problems


def check_claim(claim: Claim, evidence: dict[str, Evidence], question: str) -> list[str]:
    """Run every check that needs no model.

    Args:
        claim: The drafted claim.
        evidence: Everything the plan gathered, by ID.
        question: The question as asked.

    Returns:
        Why the claim can't be published. Empty if it passes.
    """
    if not claim.evidence_ids:
        return ["The claim cites nothing"]
    if unknown := [item for item in claim.evidence_ids if item not in evidence]:
        return [f"{item} does not exist" for item in unknown]
    cited = [evidence[item] for item in claim.evidence_ids]
    if _is_measured(cited) and not _is_fixed(claim.text, cited):
        offered = ", ".join(phrasing for item in cited for phrasing, _ in item.sentences)
        fixed = [f"A claim about a fact or a goal cites only that, and uses one of its sentences: {offered}"]
    elif not claim.text.strip():
        return ["The claim is empty"]
    else:
        fixed = []
    problems, unquoted = _quote_problems(claim.text, cited)
    if len(claim.text) > MAX_CLAIM_LENGTH:
        problems.append(f"The claim is {len(claim.text)} characters long. The limit is {MAX_CLAIM_LENGTH}")
    problems += fixed + number_problems(claim.text, cited)[0]
    if not _is_measured(cited):
        problems += word_problems(unquoted, cited)
    problems += _wording_problems(unquoted, cited, question)
    return problems
