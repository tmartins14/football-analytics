"""check — decides whether a drafted claim may be published.

Two gates. Code first: every number, rank and comparison word must match a cited
fact, and the wording rules must hold. Then a second model, which sees only the
claim and its evidence, says whether the words go further than the evidence.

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
_NUMBER = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(?: ?(%|metres?\b|meters?\b|m\b|yards?\b|km\b|seconds?\b|s\b))?")
_UNIT_NAMES = {"metre": "m", "meter": "m", "m": "m", "yard": "yards", "km": "km", "second": "s", "s": "s", "%": "%"}

_FRACTIONS = re.compile(
    r"\b(?:twice|doubled?|tripled?|treble|dozens?|half (?:of|the|its|their)|an? (?:third|quarter) of|(?:two|2|three|3)[- ](?:thirds|quarters))\b"
)
# What each comparison needs. check_claim then asks whom Canada is compared with, because being above
# the opponent says nothing about the other teams or about Canada's other matches.
_COMPARISONS = (
    # No fact holds the average of every team, so nothing can support these.
    (re.compile(r"\b(?:above|below|over|under|better than|worse than)[- ](?:the )?average\b"), "nothing"),
    (re.compile(r"\b(?:more|higher|further|longer|greater|ahead) (?:often )?than most\b|\babove most\b|\bahead of most\b|\btop half\b"), "above most"),
    (re.compile(r"\b(?:less|fewer|lower|shorter) (?:often )?than most\b|\bbelow most\b|\bbehind most\b|\bbottom half\b"), "below most"),
    (re.compile(r"\bmost of (?!any|all)|\bmajority\b"), "majority"),
    (re.compile(r"\b(?:most|highest|longest|widest|greatest|biggest|largest|best|top)\b"), "highest"),
    (re.compile(r"\b(?:least|lowest|fewest|shortest|narrowest|smallest|tightest|worst|bottom|last (?:of|among|in))\b"), "lowest"),
    (re.compile(r"\b(?:more|higher|above|greater|longer|wider|bigger|larger|ahead)\b"), "above"),
    (re.compile(r"\b(?:less|fewer|lower|below|shorter|narrower|tighter|smaller|behind)\b"), "below"),
    (re.compile(r"\b(?:better|worse|stronger|weaker|faster|slower|quicker|closer|deeper|further|than)\b"), "either"),
)  # fmt: skip
_OPPOSITE = {"above": "below", "below": "above", "either": "either"}

_CLAUSE_END = re.compile(r"[.;:](?!\d)|, (?:and|but|while|whereas)\b|\b(?:but|while|whereas)\b")
_NEGATED = re.compile(r"(?:\b(?:not|never|no|nor|neither)|n't)\b(?:\W+[\w'.%-]+){0,8}\W*$")
# Words that make the next team someone Canada played, not the one being described.
_PLAYED = r"(?:(?:against|v|vs|versus|facing|playing|with|beat|beating|over|to|from)\b (?:the )?)"
_CANADA = r"(?:the )?(?:canadians?|canada|(?:wo)?men)\b"
_OPPONENT = r"(?:canada's |their |its |the |(?:wo)?men's )*(?:opponents?|opposition|opposing (?:team|side)|(?<=the )other (?:team|side))\b"
_TEAM_GROUP = re.compile(
    r"\b(?:any|every|all|other|most|of the|among the|\d+) (?:\w+ )?(?:teams?|sides?|nations?|countries)\b|\b(?:any|every)(?:one|body)\b"
    r"|\b(?:of|in) the (?:\w+ )?(?:tournament|world cup|olympics|field)\b|\bever\b|\bhistory\b"
)
_MATCH_GROUP = re.compile(r"\b(?:match(?:es)?|games?)\b")
_START_KINDS = (r"\bthrow[- ]?ins?\b", r"\bcorners?\b", r"\bfree[- ]kicks?\b")
# What the key-moment rule measured. Any other "biggest" or "most" about a goal has no evidence.
_KEY_MOMENT = re.compile(
    r"(?:(?:biggest|largest|greatest|highest) (?:single )?swing|more than any other (?:action|touch))"
    r"(?: in the (?:(?:final|last) )?20 seconds)? before (?P<goal>[^.;]{0,60}?)\bgoal\b(?P<rest>[^.;]*)"
)
_EVERY_GOAL = re.compile(r"\b(?:any|all|every|each|other|best|tournament|teams?)\b")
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

    # Fractions such as "two-thirds" are caught before their words turn into digits.
    text = _NUMBER_WORDS.sub(cardinal, _ORDINAL_WORDS.sub(ordinal_word, text))
    return _ONE.sub("1", text)


def number_problems(text: str, cited: Sequence[Evidence]) -> tuple[list[str], int]:
    """Match every number in a claim to a reading of its evidence.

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
    return problems, checked


def _quote_problems(text: str, cited: Sequence[Evidence]) -> tuple[list[str], str]:
    """Check quoted words against the passages, and return the claim without them."""
    straight = text.replace("\u201c", '"').replace("\u201d", '"')
    passages = "\n".join(item.text for item in cited if item.kind == "passage").replace("\u2019", "'").lower()
    problems = [
        f'The quote "{quote}" is not in the cited passages'
        for quote in re.findall(r'"([^"]+)"', straight)
        if quote.replace("\u2019", "'").strip(" .,").lower() not in passages
    ]
    return problems, re.sub(r'"[^"]*"', " ", straight)


def _blank(match: re.Match) -> str:
    """Replace a match with spaces, so that every other word keeps its place."""
    return " " * len(match[0])


def _opponent_pattern(cited: Sequence[Evidence]) -> str:
    """Match the opponents by name, in full or without what follows "and"."""
    names = {item.opponent.lower() for item in cited if item.opponent}
    names |= {name.split(" and ")[0] for name in names}
    return "|".join([_OPPONENT, *(rf"(?:the )?{re.escape(name)}\b" for name in sorted(names, key=len, reverse=True))])


@dataclass(frozen=True)
class _Comparison:
    """One comparison word, and whom it compares."""

    needed: str
    word: str
    text: str  # the whole claim
    start: int
    end: int
    before: str  # the clause up to the word
    after: str  # the clause from the word on, the word left out
    subject: str  # "canada", "opponent", "unclear" or "none"
    than: str | None  # what follows "than", if anything does


def _sides(text: str, opponents: str) -> set[str]:
    """List the teams a text describes. A team that Canada only played against is left out."""
    found = set()
    for match in re.finditer(rf"\b(?P<played>{_PLAYED})?(?:(?P<opponent>{opponents})|(?P<canada>{_CANADA}))", text):
        if not match["played"]:
            found.add("opponent" if match["opponent"] else "canada")
    return found


def _read_comparison(needed: str, match: re.Match, text: str, opponents: str) -> _Comparison:
    """Work out who is compared with whom."""
    bounds = [(end.start(), end.end()) for end in _CLAUSE_END.finditer(text)]
    opens = max((end for _, end in bounds if end <= match.start()), default=0)
    closes = min((start for start, _ in bounds if start >= match.end()), default=len(text))
    before, after = text[opens : match.start()], text[match.end() : closes]
    than = after if match[0] == "than" else (after.split(" than ", 1)[1] if " than " in after else None)
    if than is None and match[0] in ("above", "below", "ahead", "behind"):
        direct = re.sub(r"^ (?:of )?", "", after)
        if re.match(rf"(?:{opponents}|{_CANADA})", direct) or _TEAM_GROUP.match(direct):
            than = direct
    described = after.split(" than ", 1)[0] if match[0] != "than" else ""
    agents = " ".join(re.findall(rf"\b(?:by|for) ((?:{opponents})|{_CANADA})", described))
    # The nearest text that names a team decides who is described.
    places = (agents, before, text[: match.start()], text[match.end() :])
    sides = next((found for place in places if (found := _sides(place, opponents))), set())
    subject = "none" if not sides else sides.pop() if len(sides) == 1 else "unclear"
    return _Comparison(needed, match[0], text, match.start(), match.end(), before, after, subject, than)


def _reference(comparison: _Comparison, opponents: str) -> str:
    """Say what follows "than": "none", "opponent", "canada", "matches", "teams" or "unknown"."""
    if comparison.than is None:
        return "none"
    than = re.sub(r"^(?:(?:by|for|of|from|what|that|those|did|it|they|was|were) )*", "", comparison.than.strip() + " ")
    if re.match(opponents, than):
        return "opponent"
    if re.match(_CANADA, than):
        return "matches" if comparison.subject == "canada" else "canada"
    if _TEAM_GROUP.search(than):
        return "teams"
    if re.match(r"(?:against|versus|vs?|when|facing)\b", than) or _MATCH_GROUP.search(than):
        return "matches"
    return "unknown"


def _direction(comparison: _Comparison, reference: str) -> str | None:
    """Turn a comparison with the opponent into what Canada's number has to be: above, below or either."""
    if reference == "none":
        flipped = {"canada": False, "opponent": True}.get(comparison.subject)
    elif reference == "opponent":
        # "Their opponents" are Canada when the claim describes the opponent, which is too unclear to check.
        flipped = None if comparison.subject == "opponent" else False
    else:
        flipped = True if reference == "canada" else None
    if flipped is None:
        return None
    return _OPPOSITE[comparison.needed] if flipped else comparison.needed


def _stands(direction: str | None, standing: frozenset[str]) -> bool:
    """Say whether a direction agrees with where Canada's number stands."""
    return bool(standing & {"above", "below"}) if direction == "either" else direction in standing


def _rank_holds(comparison: _Comparison, item: Evidence, reference: str) -> bool:
    """Check a comparison with the other teams at a tournament."""
    if comparison.subject == "opponent" or re.search(r"\b(?:against|versus)\b", comparison.before + comparison.after):
        return False
    needed = comparison.needed.removesuffix(" most")
    if needed in ("highest", "lowest") or needed != comparison.needed:
        return needed in item.standing
    if reference == "none" or (reference == "teams" and re.search(r"\bmost\b", comparison.than)):
        return _stands(needed, item.standing)
    if reference == "teams":
        # More than the other teams means more than all of them.
        return {"above": "highest", "below": "lowest"}.get(needed) in item.standing
    return False


def _match_holds(comparison: _Comparison, item: Evidence, reference: str, cited: Sequence[Evidence]) -> bool:
    """Check a comparison about one match: with the opponent, or with Canada's other matches."""
    clause = f"{comparison.before} {comparison.word} {comparison.after}"
    if comparison.needed in ("highest", "lowest"):
        # Without a match in the claim, "the most" would read as the most of any team.
        own = re.search(r"\b(?:canada's|its|their|men's)(?: \w+)? $", comparison.before)
        placed = own or _MATCH_GROUP.search(clause) or item.opponent.lower().split(" and ")[0] in comparison.text
        if not placed or _TEAM_GROUP.search(clause) or comparison.subject == "opponent":
            return False
        return comparison.needed in item.standing
    if comparison.needed not in _OPPOSITE:
        return False
    if reference != "matches":
        return reference != "teams" and _stands(_direction(comparison, reference), item.standing)
    if comparison.subject == "opponent" or comparison.needed == "either":
        return False
    others = [
        other
        for other in cited
        if other.opponent and other.metric_id == item.metric_id and other.id != item.id
        and re.search(rf"\b{re.escape(other.opponent.lower().split(' and ')[0])}\b", comparison.than)
    ]  # fmt: skip
    if others:
        # Both matches are cited, so Canada's two numbers can be compared.
        value, values = item.readings[0].value, [other.readings[0].value for other in others]
        return value > max(values) if comparison.needed == "above" else value < min(values)
    named_match = re.match(r"(?:\w+ ){0,3}?(?:against|versus|vs?|facing)\b", comparison.than)
    half = re.search(r"\b(?:half|minutes?)\b", comparison.than)
    return not named_match and not half and {"above": "highest", "below": "lowest"}[comparison.needed] in item.standing


def _goal_holds(comparison: _Comparison, item: Evidence, reference: str) -> bool:
    """Check a comparison about goals: the key moment's swing, or how most of the goals started."""
    if item.id != "goal:starts":
        found = _KEY_MOMENT.match(comparison.text, comparison.start)
        return found is not None and not _EVERY_GOAL.search(f"{found['goal']} {found['rest']}")
    if comparison.needed not in ("majority", "above") or "above" not in item.standing or reference not in ("none", "unknown"):
        return False
    if comparison.than is not None and not re.match(r"(?:from )?open play\b", comparison.than.strip()):
        return False
    started = comparison.after.split(" than ", 1)[0]
    set_piece = re.search(r"\bset[- ]pieces?\b", started) or all(re.search(kind, started) for kind in _START_KINDS)
    other_start = re.search(r"\b(?:open play|goalkeepers?)\b", started)
    return bool(re.search(r"\bgoals\b", started) and set_piece) and not other_start and not _TEAM_GROUP.search(started)


def _described_matches(comparison: _Comparison, items: Sequence[Evidence]) -> list[list[Evidence]]:
    """Group match facts by opponent, and keep the match named nearest to the comparison."""
    groups: dict[str, list[Evidence]] = {}
    for item in items:
        groups.setdefault(item.opponent.lower().split(" and ")[0], []).append(item)
    # What follows "than" is what the match is compared with, not the match itself.
    than = comparison.text.find(" than ", comparison.start)
    text = comparison.text if than < 0 or _MATCH_GROUP.search(comparison.than or "") else comparison.text[:than]
    distances = {}
    for name in groups:
        for match in re.finditer(rf"\b{re.escape(name)}\b", text):
            distance = min(abs(match.start() - comparison.end), abs(comparison.start - match.end()))
            distances[name] = min(distance, distances.get(name, distance))
    if not distances and than >= 0:
        distances = {name: 0 for name in groups if re.match(rf" than (?:the )?{re.escape(name)}\b", comparison.text[than:])}
    return [groups[min(distances, key=distances.get)]] if distances else list(groups.values())


def _holds(comparison: _Comparison, measured: Sequence[Evidence], opponents: str) -> bool:
    """Say whether a cited fact supports a comparison with the same others."""
    if comparison.needed == "nothing" or _NEGATED.search(comparison.before):
        return False
    reference = _reference(comparison, opponents)
    matches = [item for item in measured if item.opponent]
    for item in measured:
        if item.kind == "goal" and _goal_holds(comparison, item, reference):
            return True
        if item.id.endswith(":rank") and _rank_holds(comparison, item, reference):
            return True
        if item.id.endswith(":average") and comparison.needed in _OPPOSITE and reference in ("none", "opponent", "canada"):
            if _stands(_direction(comparison, reference), item.standing):
                return True
    # With several matches cited and none of them named, every one of them has to agree.
    groups = _described_matches(comparison, matches)
    return bool(groups) and all(any(_match_holds(comparison, item, reference, matches) for item in group) for group in groups)


def _comparison_problems(text: str, cited: Sequence[Evidence]) -> list[str]:
    """Check each comparison word against where Canada's number stands, and against whom."""
    measured = [item for item in cited if item.kind != "passage"]
    passages = "\n".join(item.text.lower() for item in cited)
    opponents = _opponent_pattern(measured)
    plain = _plain(text)
    left = _RANK.sub(_blank, plain)
    problems = [f'"{match[0]}" is not a number in the facts. Give the numbers' for match in _FRACTIONS.finditer(text.lower())]
    checked: list[int] = []
    for pattern, needed in _COMPARISONS:
        for match in pattern.finditer(left):
            if measured:
                # In "more time than most", the comparison word is "more". It is checked against most teams.
                if match[0] == "most" and plain.endswith("than ", 0, match.start()):
                    continue
                # "Than" belongs to the comparison word before it, which has been checked.
                earlier = [end for end in checked if end <= match.start()]
                if match[0] == "than" and any(not _CLAUSE_END.search(plain, end, match.start()) for end in earlier):
                    continue
                holds = _holds(_read_comparison(needed, match, plain, opponents), measured, opponents)
            else:
                holds = re.search(rf"\b{re.escape(match[0])}\b", passages) is not None
            if not holds:
                problems.append(f'No cited fact supports the comparison "{match[0]}"')
            checked.append(match.end())
        left = pattern.sub(_blank, left)
    return problems


def _about_paris(item: Evidence) -> bool:
    """Say whether evidence rests on Paris 2024, whatever kind it is."""
    return item.team_set != "men" and _PARIS.search(f"{item.label}\n{item.text}".lower()) is not None


def _wording_problems(text: str, cited: Sequence[Evidence], question: str) -> list[str]:
    """Check the project's wording rules."""
    plain = _plain(text)
    facts = [item for item in cited if item.kind == "fact"]
    team_sets = {item.team_set for item in facts}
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
    if not claim.text.strip():
        return ["The claim is empty"]
    if not claim.evidence_ids:
        return ["The claim cites nothing"]
    if unknown := [item for item in claim.evidence_ids if item not in evidence]:
        return [f"{item} does not exist" for item in unknown]
    cited = [evidence[item] for item in claim.evidence_ids]
    problems, unquoted = _quote_problems(claim.text, cited)
    if len(claim.text) > MAX_CLAIM_LENGTH:
        problems.append(f"The claim is {len(claim.text)} characters long. The limit is {MAX_CLAIM_LENGTH}")
    problems += number_problems(claim.text, cited)[0]
    problems += _comparison_problems(unquoted, cited)
    problems += _wording_problems(unquoted, cited, question)
    return problems
