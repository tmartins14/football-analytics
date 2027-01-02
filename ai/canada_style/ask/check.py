"""check — decides whether a drafted claim may be published.

Two gates. Code first: a claim has to be, word for word, a sentence that its evidence offers.
`tools.py` writes the sentences about facts and goals, and `library/sentences.yaml` lists the
ones about passages. The draft only names one, so a model never writes a claim. The sentence
is then read again for its numbers and for the project's wording rules.

Then a second model, which sees only the claim and its evidence, checks it again.

The number check is adapted from Matchproof's `reconcile.py`, and the judge's prompt
from its `judge.v3.md` (github.com/tmartins14/matchproof, MIT, Copyright (c) 2026
Tyler Martins).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from ai.canada_style.ask.index import OUTSIDE_VIEWS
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


def _is_fixed(text: str, cited: Sequence[Evidence]) -> bool:
    """Say whether a claim is a sentence that the one thing it cites offers."""
    return len(cited) == 1 and text in dict(cited[0].sentences).values()


def number_problems(text: str, cited: Sequence[Evidence]) -> tuple[list[str], int]:
    """Match every number in a claim to a reading of its evidence.

    This reads the finished sentence again and does not trust how it was made. It can't
    tell whose number it is, so a claim that its evidence does not offer counts as one
    more number that does not match.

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
    if not _is_fixed(text, cited):
        check(False, "The sentence")
    return problems, checked


def write_claim(sentence: str, evidence_id: str, evidence: dict[str, Evidence]) -> Claim:
    """Copy the sentence a draft picked into a claim.

    Args:
        sentence: The name of a sentence, such as "rank" or "s1".
        evidence_id: The evidence that offers it.
        evidence: Everything the plan gathered, by ID.

    Returns:
        The claim. Its text is empty if no such sentence exists, and check_claim blocks it.
    """
    offered = dict(evidence[evidence_id].sentences) if evidence_id in evidence else {}
    return Claim(offered.get(sentence, ""), (evidence_id,))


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
    problems = []
    if not _is_fixed(claim.text, cited):
        offered = "; ".join(f"{item.id}: {', '.join(name for name, _ in item.sentences) or 'none'}" for item in cited)
        problems.append(f"A claim cites one thing and uses one of its sentences. Offered: {offered}")
    if len(claim.text) > MAX_CLAIM_LENGTH:
        problems.append(f"The claim is {len(claim.text)} characters long. The limit is {MAX_CLAIM_LENGTH}")
    problems += number_problems(claim.text, cited)[0]
    problems += _wording_problems(claim.text, cited, question)
    return problems


def _voice(claim: Claim, item: Evidence) -> str | None:
    """Return whose voice a claim carries, or None for a fact, a goal or an unknown sentence."""
    voices = zip((text for _, text in item.sentences), item.voices, strict=False)
    return next((voice for text, voice in voices if text == claim.text), None)


def lead_problems(claim: Claim, evidence: dict[str, Evidence]) -> list[str]:
    """Check that a view from outside does not lead an answer that Canada's own voices or a fact could lead.

    This only holds for the main claim. Beside it, a writer's view is welcome.

    Two cases are left to the prompt. An article about the women's 2026 team may lead, because nothing about that team
    was measured and its coach's wishes do not say what happens. And a Canada sentence in the writer's own passage does
    not count, because it would keep its neighbours from ever leading.

    Args:
        claim: The main claim.
        evidence: Everything the plan gathered, by ID.

    Returns:
        Why the claim can't lead the answer. Empty if it can.
    """
    item = evidence.get(claim.evidence_ids[0]) if claim.evidence_ids else None
    if item is None or item.reported or _voice(claim, item) not in OUTSIDE_VIEWS:
        return []
    better = [
        other.id
        for other in evidence.values()
        if other.id != item.id
        and (other.kind != "passage" or "canada" in other.voices)
        and {item.team_set, other.team_set} != {"men", "women"}
    ]
    if not better:
        return []
    return [
        "A writer's or an opponent's view can't be the main claim when the evidence has a fact or a sentence in Canada's own "
        f"voice. It may stand beside one. Pick the main claim from: {', '.join(better)}"
    ]
