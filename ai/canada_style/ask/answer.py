"""answer — plans the lookups, gathers the evidence, drafts claims and checks them.

Models choose lookups, pick sentences about facts and write sentences about passages.
Python runs the lookups, writes every sentence that holds a number, checks the claims and
decides what is kept. A saved answer is used again until its question, evidence,
prompts or models change.
"""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from ai.canada_style.ask.check import NAMES, OPPONENTS, PLAIN_WORDS, Claim, check_claim, missing_holds, write_claim
from ai.canada_style.ask.model_calls import CACHE_DIR, ModelCaller
from ai.canada_style.ask.tools import (
    PHRASINGS,
    TOOL_NAMES,
    Evidence,
    Reading,
    ToolError,
    Tools,
    evidence_block,
    match_gaps,
)
from ai.canada_style.build import write_json

MAX_LOOKUPS = 6
MAX_CLAIMS = 4
NO_ANSWER = "The evidence gathered does not answer this question."
MAIN_CLAIM_DROPPED = "The evidence did not support an answer that passed every check."


def _object(properties: dict) -> dict:
    """Build a schema for an object whose properties are all required."""
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


_TEXT = {"type": "string"}
_TEXT_OR_NULL = {"type": ["string", "null"]}
PLAN_SCHEMA = _object(
    {
        "lookups": {
            "type": "array",
            "items": _object(
                {"tool": {"type": "string", "enum": list(TOOL_NAMES)}}
                | dict.fromkeys(("query", "team", "principle", "metric_id", "match_id", "goal_id"), _TEXT_OR_NULL)
            ),
        }
    }
)
DRAFT_SCHEMA = _object(
    {
        "status": {"type": "string", "enum": ["answered", "not_measured"]},
        "claims": {
            "type": "array",
            "items": _object(
                {
                    "phrasing": {"type": "string", "enum": [*PHRASINGS, "passage"]},
                    "text": _TEXT_OR_NULL,
                    "evidence_ids": {"type": "array", "items": _TEXT},
                }
            ),
        },
        "missing": _TEXT_OR_NULL,
    }
)
# The words a claim about a passage may use. They are part of the message, so a draft can keep to them.
PASSAGE_WORDS = " ".join([*sorted(PLAIN_WORDS), *sorted(NAMES | OPPONENTS)])
JUDGE_SCHEMA = _object({"supported": {"type": "boolean"}, "problem": _TEXT_OR_NULL, "reason": _TEXT})


@dataclass(frozen=True)
class Question:
    """One entry of questions.yaml."""

    id: str
    type: str
    holdout: bool
    publish: bool
    text: str
    expect: str
    expected_passages: tuple[str, ...] = ()


def _hash(content: object) -> str:
    """Hash any JSON content."""
    return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def evidence_to_json(evidence: Evidence) -> dict:
    """Write evidence as JSON, for the saved trace.

    Args:
        evidence: One result of a lookup.

    Returns:
        Its fields.
    """
    return asdict(evidence) | {"readings": [asdict(item) for item in evidence.readings], "standing": sorted(evidence.standing)} | {
        "sentences": [list(pair) for pair in evidence.sentences]
    }


def evidence_from_json(content: dict) -> Evidence:
    """Read evidence back from a saved trace.

    Args:
        content: Result of evidence_to_json.

    Returns:
        The evidence.
    """
    readings = tuple(Reading(**item) for item in content["readings"])
    sentences = tuple((phrasing, text) for phrasing, text in content["sentences"])
    return Evidence(**content | {"readings": readings, "standing": frozenset(content["standing"]), "sentences": sentences})


def _data_block(name: str, content: object) -> str:
    """Put data inside a tag that the data itself can't close."""
    text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, indent=1).replace("<", "\\u003c")
    return f"<{name}>\n{text}\n</{name}>"


class Answerer:
    """Answers questions with one set of tools, one caller and one cache."""

    def __init__(self, tools: Tools, caller: ModelCaller, cache_dir: Path = CACHE_DIR) -> None:
        self.tools = tools
        self.caller = caller
        self.cache_dir = cache_dir

    def answer(self, question: Question) -> dict:
        """Answer one question, from the cache if nothing has changed.

        Args:
            question: The question.

        Returns:
            The answer with its trace: the plan, the evidence, and every
            attempt with the reasons claims failed.

        Raises:
            CapReachedError: The daily cap stopped the run. Nothing is saved.
            ModelCallError: A call failed. Nothing is saved.
        """
        lookups = self._plan(question)
        evidence, tool_errors = self._gather(lookups)
        steps = self.caller.config.steps
        key = _hash(
            {
                "question": question.text,
                "evidence": [evidence_to_json(item) for item in evidence.values()],
                "passage_words": PASSAGE_WORDS,
                "prompts": [step.prompt for step in steps.values()],
                "models": [[step.model, step.effort] for step in steps.values()],
            }
        )
        path = self.cache_dir / f"answer-{key}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))

        status, claims, missing, attempts = self._draft_and_check(question, evidence)
        record = {
            "question_id": question.id,
            "question": question.text,
            "status": status,
            "claims": [{"text": claim.text, "evidence_ids": list(claim.evidence_ids)} for claim in claims],
            "missing": missing,
            "model": steps["draft"].model,
            "cache_key": key,
            "prompt_versions": [step.prompt_version for step in steps.values()],
            "lookups": lookups,
            "tool_errors": tool_errors,
            "attempts": attempts,
            "evidence": [evidence_to_json(item) for item in evidence.values()],
        }
        write_json(path, record)
        return record

    def _plan(self, question: Question) -> list[dict]:
        """Ask the model which lookups to run, or read the saved plan."""
        menu = self.tools.menu()
        step = self.caller.config.steps["plan"]
        key = _hash({"question": question.text, "menu": menu, "prompt": step.prompt, "model": [step.model, step.effort]})
        path = self.cache_dir / f"plan-{key}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))["lookups"]
        user = f"{_data_block('question', question.text)}\n\n{_data_block('menu', menu)}"
        lookups = self.caller.call(question.id, "plan", user, PLAN_SCHEMA, [])["lookups"][:MAX_LOOKUPS]
        write_json(path, {"question_id": question.id, "question": question.text, "lookups": lookups})
        return lookups

    def _gather(self, lookups: list[dict]) -> tuple[dict[str, Evidence], list[str]]:
        """Run the lookups. One that can't run is noted, and the others still count."""
        evidence: dict[str, Evidence] = {}
        errors = []
        for lookup in lookups:
            try:
                evidence.update({item.id: item for item in self.tools.run(lookup)})
            except ToolError as error:
                errors.append(str(error))
        return evidence, errors

    def _draft_and_check(
        self, question: Question, evidence: dict[str, Evidence]
    ) -> tuple[str, list[Claim], str | None, list[dict]]:
        """Draft, check, and try once more with the reasons if a claim failed."""
        gaps = [gap.missing for gap in self.tools.list_gaps()]
        message = "\n\n".join(
            (
                _data_block("question", question.text),
                _data_block("evidence", evidence_block(list(evidence.values()), with_sentences=True)),
                _data_block("known_gaps", gaps),
                _data_block("passage_words", PASSAGE_WORDS),
            )
        )
        judged: dict[Claim, list[str]] = {}
        attempts: list[dict] = []
        kept: list[Claim] = []
        for _ in range(2):
            user = message
            if attempts:
                user += "\n\n" + _data_block("earlier_attempt", attempts[-1]["claims"])
            draft = self.caller.call(question.id, "draft", user, DRAFT_SCHEMA, list(evidence))
            drafted = draft["claims"][:MAX_CLAIMS]
            claims = [write_claim(item["phrasing"], item["text"], item["evidence_ids"], evidence) for item in drafted]
            if draft["status"] == "not_measured" or not claims:
                attempts.append({"status": "not_measured", "claims": [], "missing": draft["missing"]})
                return "not_measured", [], self._missing(question, draft["missing"]), attempts
            for claim in claims:
                if claim not in judged:
                    judged[claim] = self._check(question, claim, evidence)
            attempts.append(
                {
                    "status": "answered",
                    "claims": [
                        {
                            "phrasing": item["phrasing"],
                            "text": claim.text,
                            "evidence_ids": list(claim.evidence_ids),
                            "problems": judged[claim],
                        }
                        for item, claim in zip(drafted, claims, strict=True)
                    ],
                    "missing": None,
                }
            )
            kept = [claim for claim in claims if not judged[claim]]
            if len(kept) == len(claims):
                return "answered", kept, None, attempts
        if judged[claims[0]]:
            return "not_measured", [], self._missing(question, MAIN_CLAIM_DROPPED), attempts
        return "answered", kept, None, attempts

    def _check(self, question: Question, claim: Claim, evidence: dict[str, Evidence]) -> list[str]:
        """Run the code checks, then the judge if they pass."""
        if problems := check_claim(claim, evidence, question.text):
            return problems
        cited = [evidence[item] for item in claim.evidence_ids]
        user = f"{_data_block('claim', json.dumps(claim.text, ensure_ascii=False).replace('<', chr(92) + 'u003c'))}\n\n"
        user += _data_block("evidence", evidence_block(cited))
        verdict = self.caller.call(question.id, "judge", user, JUDGE_SCHEMA, list(claim.evidence_ids))
        return [] if verdict["supported"] else [f"Judge, {verdict['problem'] or 'not supported'}: {verdict['reason']}"]

    def _missing(self, question: Question, drafted: str | None) -> str:
        """Say what is missing. A known gap has fixed wording, and a drafted reason keeps to the words for passages."""
        if gaps := match_gaps(question.text):
            return " ".join(gap.missing for gap in gaps)
        if drafted == MAIN_CLAIM_DROPPED or (drafted and missing_holds(drafted)):
            return drafted
        return NO_ANSWER


def receipts(record: dict, claim: dict) -> list[dict]:
    """List what a claim rests on, as the contract's receipts.

    Args:
        record: A saved answer.
        claim: One of its claims.

    Returns:
        Kind, ID, label and URL for each piece of evidence.
    """
    evidence: Sequence[dict] = record["evidence"]
    by_id = {item["id"]: item for item in evidence}
    return [{key: by_id[item][key] for key in ("kind", "id", "label", "url")} for item in claim["evidence_ids"]]
