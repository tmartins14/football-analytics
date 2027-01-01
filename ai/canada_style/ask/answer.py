"""answer — plans the lookups, gathers the evidence, drafts claims and checks them.

Models choose lookups and pick sentences by name. Python runs the lookups, copies the picked
sentences into the claims, checks them and decides what is kept. A saved answer is used again until its question, evidence,
prompts or models change.
"""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from ai.canada_style.ask.check import Claim, check_claim, lead_problems, write_claim
from ai.canada_style.ask.model_calls import CACHE_DIR, ModelCaller
from ai.canada_style.ask.tools import (
    MAIN_CLAIM_FAILED,
    NO_ANSWER,
    REASONS,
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
_PICK = _object({"evidence_id": _TEXT, "sentence": _TEXT})
# The main claim has its own field, so a draft can't leave open which claim answers the question.
DRAFT_SCHEMA = _object(
    {
        "status": {"type": "string", "enum": ["answered", "not_measured"]},
        "main_claim": {"anyOf": [_PICK, {"type": "null"}]},
        "other_claims": {"type": "array", "items": _PICK},
        "missing": _TEXT_OR_NULL,
    }
)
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
        "sentences": [list(pair) for pair in evidence.sentences],
        "voices": list(evidence.voices),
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
    changed = {"readings": readings, "standing": frozenset(content["standing"]), "sentences": sentences, "voices": tuple(content["voices"])}
    return Evidence(**content | changed)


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
                "reasons": REASONS,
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
        """Draft, check, and try once more with the reasons if a claim failed.

        The first draft's main claim decides the answer. If it fails, the retry has to fix it or put
        another claim in its place. A claim that the first draft only offered beside it does not count, unless
        the main claim was true and only failed because a writer's view may not lead. Then the two may swap.
        """
        message = "\n\n".join(
            (
                _data_block("question", question.text),
                _data_block("evidence", evidence_block(list(evidence.values()), with_sentences=True)),
                _data_block("reasons", {key: text for key, text in REASONS.items() if key != MAIN_CLAIM_FAILED}),
            )
        )
        judged: dict[Claim, list[str]] = {}
        attempts: list[dict] = []
        passed_main: Claim | None = None
        first_others: set[Claim] = set()
        for _ in range(2):
            user = message
            if attempts:
                user += "\n\n" + _data_block("earlier_attempt", attempts[-1]["claims"])
            draft = self.caller.call(question.id, "draft", user, DRAFT_SCHEMA, list(evidence))
            if draft["status"] == "not_measured" or not (draft["main_claim"] or passed_main):
                attempts.append({"status": "not_measured", "claims": [], "missing": draft["missing"]})
                # Leaving the main claim out of a retry does not mend it.
                left_out = draft["status"] == "answered" and len(attempts) > 1
                return "not_measured", [], self._missing(question, MAIN_CLAIM_FAILED if left_out else draft["missing"]), attempts
            picks = [pick for pick in (draft["main_claim"], *draft["other_claims"]) if pick][:MAX_CLAIMS]
            claims = [write_claim(pick["sentence"], pick["evidence_id"], evidence) for pick in picks]
            for claim in claims:
                if claim not in judged:
                    judged[claim] = self._check(question, claim, evidence)
            # Kept apart from the other checks, because a claim that can't lead may still stand beside the one that does.
            lead = lead_problems(claims[0], evidence) if draft["main_claim"] and not passed_main else []
            problems = [judged[claim] + (lead if index == 0 else []) for index, claim in enumerate(claims)]
            attempts.append(
                {
                    "status": "answered",
                    "claims": [
                        {
                            "main": pick is draft["main_claim"],
                            "evidence_id": pick["evidence_id"],
                            "sentence": pick["sentence"],
                            "text": claim.text,
                            "problems": found,
                        }
                        for pick, claim, found in zip(picks, claims, problems, strict=True)
                    ],
                    "missing": None,
                }
            )
            kept = list(dict.fromkeys(claim for claim, found in zip(claims, problems, strict=True) if not found))
            if len(attempts) == 1:
                first_others = set() if lead and not judged[claims[0]] else set(claims[1:])
                passed_main = None if problems[0] else claims[0]
                if not any(problems):
                    return "answered", kept, None, attempts
        if passed_main:
            return "answered", list(dict.fromkeys([passed_main, *kept]))[:MAX_CLAIMS], None, attempts
        if problems[0] or claims[0] in first_others:
            return "not_measured", [], self._missing(question, MAIN_CLAIM_FAILED), attempts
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

    def _missing(self, question: Question, reason: str | None) -> str:
        """Say what is missing, in fixed words. A known gap in the question comes before the reason a draft picked."""
        if gaps := match_gaps(question.text):
            return " ".join(gap.missing for gap in gaps)
        return REASONS.get(reason or NO_ANSWER, REASONS[NO_ANSWER])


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
