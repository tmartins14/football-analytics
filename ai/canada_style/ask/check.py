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
# What each comparison needs: where Canada's number must stand against the others.
_COMPARISONS = (
    # No fact holds the average of every team, so nothing can support these.
    (re.compile(r"\b(?:above|below|over|under|better than|worse than)[- ](?:the )?average\b"), "nothing"),
    (re.compile(r"\b(?:more|higher|further|longer|greater|ahead) (?:often )?than most\b|\babove most\b|\bahead of most\b|\btop half\b|\bmost of (?!any|all)|\bmajority\b"), "above"),
    (re.compile(r"\b(?:less|fewer|lower|shorter) (?:often )?than most\b|\bbelow most\b|\bbehind most\b|\bbottom half\b"), "below"),
    (re.compile(r"\b(?:most|highest|longest|widest|greatest|biggest|largest|best|top)\b"), "highest"),
    (re.compile(r"\b(?:least|lowest|fewest|shortest|narrowest|smallest|tightest|worst|bottom|last (?:of|among|in))\b"), "lowest"),
    (re.compile(r"\b(?:more|higher|above|greater|longer|wider|bigger|larger|ahead)\b"), "above"),
    (re.compile(r"\b(?:less|fewer|lower|below|shorter|narrower|tighter|smaller|behind)\b"), "below"),
    (re.compile(r"\b(?:better|worse|stronger|weaker|faster|slower|quicker|closer|deeper|further|than)\b"), "either"),
)  # fmt: skip
_CAUSES = re.compile(
    r"\b(?:because|due to|owing to|thanks to|caus(?:e|es|ed|ing)|led to|leads to|leading to|result(?:s|ed|ing)? in|as a result"
    r"|so that|therefore|which is why|explains?|meant that|means that)\b|, so\b"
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


def _comparison_problems(text: str, cited: Sequence[Evidence]) -> list[str]:
    """Check each comparison word against where Canada's number stands."""
    measured = [item for item in cited if item.kind != "passage"]
    standing = frozenset().union(*(item.standing for item in measured))
    passages = "\n".join(item.text.lower() for item in cited)
    left = _RANK.sub(" ", _plain(text))
    problems = [f'"{match[0]}" is not a number in the facts. Give the numbers' for match in _FRACTIONS.finditer(text.lower())]
    for pattern, needed in _COMPARISONS:
        for match in pattern.finditer(left):
            if measured:
                holds = bool(standing & {"above", "below"}) if needed == "either" else needed in standing
            else:
                holds = re.search(rf"\b{re.escape(match[0])}\b", passages) is not None
            if not holds:
                problems.append(f'No cited fact supports the comparison "{match[0]}"')
        left = pattern.sub(" ", left)
    return problems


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
    if "women" in team_sets or "paris 2024" in plain:
        if "paris 2024" not in plain or not re.search(r"\bbefore\b[^.]*\bstoney\b", plain):
            problems.append("Say that this is from Paris 2024, before Casey Stoney")
    if any(item.reported for item in cited) and not re.search(r"\breport", plain):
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
