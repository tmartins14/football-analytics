"""evaluate — runs the question set, scores it, and exports the approved-to-show answers.

Writes EVAL.md, claim_marks.yaml (for Tyler to fill in) and, once all 25 questions
have run, output/answers.json. Holdout questions run only after the prompts are frozen.

Usage:
    python -m ai.canada_style.ask.evaluate                   # what `make canada-answers` runs
    python -m ai.canada_style.ask.evaluate --dry-run         # estimate only, no call
    python -m ai.canada_style.ask.evaluate --release-check   # fails until Tyler approved every answer
"""

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import yaml

from ai.canada_style.ask.answer import Answerer, Question, evidence_from_json, receipts
from ai.canada_style.ask.check import Claim, check_claim, number_problems
from ai.canada_style.ask.index import ASK_DIR, Library, LibraryError, read_passages
from ai.canada_style.ask.model_calls import (
    CACHE_DIR,
    CapReachedError,
    Config,
    ConfigError,
    GateError,
    ModelCaller,
    ModelCallError,
    connect,
    load_config,
)
from ai.canada_style.ask.tools import Tools
from ai.canada_style.build import Paths, start_run, write_json
from ai.canada_style.export_visuals import EXCLUDED_LABEL, EXCLUDED_REASON, ExportError, validate
from ai.canada_style.fetch import write_atomic

QUESTIONS_PATH = ASK_DIR / "questions.yaml"
MARKS_PATH = ASK_DIR / "claim_marks.yaml"
EVAL_PATH = ASK_DIR / "EVAL.md"
ANSWERS_NAME = "answers.json"
HOLDOUT_NAME = "holdout_run.json"
QUESTION_COUNT = 25
MAX_ANSWERS = 10

# Guesses for the estimate, in tokens in and out. A draft also gets the sentences it can pick. Real use is in the call log.
TYPICAL_TOKENS = {"plan": (4_000, 800), "draft": (5_000, 1_500), "judge": (2_000, 500)}
TYPICAL_CALLS = {"plan": 1, "draft": 1.5, "judge": 3}
MOST_CALLS = {"plan": 1, "draft": 2, "judge": 8}
# The largest input expected for each step, for the upper figure.
LARGEST_INPUT = {"plan": 8_000, "draft": 17_000, "judge": 5_000}

MARKS_HEADER = """\
# Tyler marks each claim: supported: true or false. null means not marked yet.
# `make canada-answers` adds new claims here and never changes a mark.
"""


class EvaluationError(RuntimeError):
    """The question set or a saved holdout run breaks the rules."""


@dataclass(frozen=True)
class Score:
    """One measure and its target."""

    name: str
    value: float | None
    shown: str
    target: str
    met: bool | None


def load_questions(path: Path = QUESTIONS_PATH) -> tuple[list[Question], str | None]:
    """Read questions.yaml.

    Args:
        path: The YAML file.

    Returns:
        The 25 questions, and who approved them.

    Raises:
        EvaluationError: There are not 25 questions with different IDs.
    """
    content = yaml.safe_load(path.read_text(encoding="utf-8"))
    questions = [
        Question(
            id=row["id"],
            type=row["type"],
            holdout=row["holdout"],
            publish=row["publish"],
            text=row["q"],
            expect=row["expect"],
            expected_passages=tuple(row.get("expected_passages") or ()),
        )
        for row in content["questions"]
    ]
    if len({question.id for question in questions}) != QUESTION_COUNT or len(questions) != QUESTION_COUNT:
        raise EvaluationError(f"questions.yaml needs {QUESTION_COUNT} questions with different IDs")
    return questions, content["approved_by"]


def estimate(config: Config, question_count: int) -> tuple[float, float]:
    """Estimate what a run with an empty cache costs.

    Args:
        config: Models and prices.
        question_count: How many questions will run.

    Returns:
        A typical cost and the highest cost, in US dollars. The daily cap
        stops a run before the second can pass it.
    """
    typical = sum(TYPICAL_CALLS[name] * step.cost(*TYPICAL_TOKENS[name]) for name, step in config.steps.items())
    most = sum(
        MOST_CALLS[name] * step.cost(LARGEST_INPUT[name], step.max_output_tokens) for name, step in config.steps.items()
    )
    return typical * question_count, most * question_count


def choose_questions(questions: list[Question], config: Config, cache_dir: Path = CACHE_DIR) -> list[Question]:
    """Pick the questions that may run now.

    Args:
        questions: All 25.
        config: Holds the hash of the frozen prompts.
        cache_dir: Where an earlier holdout run is recorded.

    Returns:
        The 20 open questions, and the 5 holdouts if the prompts are frozen.

    Raises:
        EvaluationError: The prompts changed after they were frozen or after
            the holdouts ran.
    """
    record = cache_dir / HOLDOUT_NAME
    if record.exists() and json.loads(record.read_text(encoding="utf-8"))["prompts_hash"] != config.prompts_hash:
        raise EvaluationError("The holdouts have already run with other prompts. They run once")
    if config.frozen_prompts is None:
        return [question for question in questions if not question.holdout]
    if config.frozen_prompts != config.prompts_hash:
        raise EvaluationError("frozen_prompts does not match the prompts, so they changed after they were frozen")
    return questions


def run_questions(
    questions: list[Question], answerer: Answerer, cache_dir: Path = CACHE_DIR
) -> tuple[dict[str, dict], dict[str, str]]:
    """Answer each question.

    Args:
        questions: Result of choose_questions.
        answerer: Answers one question.
        cache_dir: Where the holdout run is recorded.

    Returns:
        Saved answers by question ID, and why each other question has none.
    """
    if any(question.holdout for question in questions) and not (cache_dir / HOLDOUT_NAME).exists():
        write_json(
            cache_dir / HOLDOUT_NAME,
            {
                "prompts_hash": answerer.caller.config.prompts_hash,
                "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            },
        )
    records, failures = {}, {}
    for question in questions:
        try:
            records[question.id] = answerer.answer(question)
        except ModelCallError as error:
            failures[question.id] = str(error)
        except CapReachedError as error:
            failures |= {left.id: str(error) for left in questions if left.id not in records and left.id not in failures}
            break
    return records, failures


def find_passage_misses(questions: list[Question], library: Library) -> dict[str, list[str]]:
    """Search for each question that has expected passages.

    Args:
        questions: The questions that ran.
        library: The searchable passages.

    Returns:
        For each question with no expected passage in the top five, what was
        found. Questions that hit map to an empty list.
    """
    results = {}
    for question in questions:
        if question.expected_passages:
            found = [passage.passage_id for passage in library.search(question.text)]
            results[question.id] = [] if set(found) & set(question.expected_passages) else found
    return results


def update_marks(records: dict[str, dict], path: Path = MARKS_PATH) -> list[dict]:
    """Add new claims to claim_marks.yaml, keeping Tyler's marks.

    Args:
        records: Saved answers by question ID.
        path: The YAML file.

    Returns:
        One entry per current claim.
    """
    saved = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None
    marks = {(mark["question_id"], mark["claim"]): mark["supported"] for mark in saved or []}
    entries = [
        {"question_id": key, "claim": claim["text"], "supported": marks.get((key, claim["text"]))}
        for key, record in records.items()
        for claim in record["claims"]
    ]
    text = yaml.safe_dump(entries, allow_unicode=True, sort_keys=False, width=1000)
    write_atomic(path, (MARKS_HEADER + text).encode())
    return entries


def _share(part: int, whole: int) -> float | None:
    """Divide, or return None when there is nothing to count."""
    return part / whole if whole else None


def _percent(value: float | None) -> str:
    """Write a share as a percentage."""
    return "not scored yet" if value is None else f"{value:.1%}"


def score(questions: list[Question], records: dict[str, dict], misses: dict[str, list[str]], marks: list[dict]) -> list[Score]:
    """Score the four measures.

    Args:
        questions: All 25.
        records: Saved answers by question ID.
        misses: Result of find_passage_misses.
        marks: Result of update_marks.

    Returns:
        The scores in the spec's order.
    """
    passages = _share(sum(not found for found in misses.values()), len(misses))
    wrong = checked = 0
    for record in records.values():
        evidence = {item["id"]: evidence_from_json(item) for item in record["evidence"]}
        for claim in record["claims"]:
            problems, count = number_problems(claim["text"], [evidence[item] for item in claim["evidence_ids"]])
            wrong, checked = wrong + len(problems), checked + count
    numbers = _share(checked - wrong, checked)
    marked = [mark["supported"] for mark in marks if mark["supported"] is not None]
    supported = _share(sum(marked), len(marked)) if marks and len(marked) == len(marks) else None
    must_refuse = [question.id for question in questions if question.type == "refuse"]
    refused = sum(records[key]["status"] == "not_measured" for key in must_refuse if key in records)
    all_ran = all(key in records for key in must_refuse)
    return [
        Score("Right passage in the top five", passages, _percent(passages), "at least 90%", passages and passages >= 0.9),
        Score("Numbers matched", numbers, _percent(numbers), "100%", numbers and numbers == 1),
        Score("Claims supported", supported, _percent(supported), "at least 95%", supported and supported >= 0.95),
        Score("Correct refusals", refused, f"{refused} of {len(must_refuse)}", "5 of 5", refused == 5 if all_ran else None),
    ]


def list_failures(
    questions: list[Question], records: dict[str, dict], errors: dict[str, str], misses: dict[str, list[str]], marks: list[dict]
) -> list[str]:
    """Collect every failure and its reason.

    Args:
        questions: All 25.
        records: Saved answers by question ID.
        errors: Why each other question has no answer.
        misses: Result of find_passage_misses.
        marks: Result of update_marks.

    Returns:
        One line per failure.
    """
    lines = [f"{key}: no answer. {reason}" for key, reason in errors.items()]
    lines += [f"{key}: no expected passage in the top five. Found {', '.join(found)}" for key, found in misses.items() if found]
    lines += [f'{mark["question_id"]}: Tyler marked as not supported: "{mark["claim"]}"' for mark in marks if mark["supported"] is False]
    for question in questions:
        record = records.get(question.id)
        if record is None:
            continue
        refused = record["status"] == "not_measured"
        if question.type == "refuse" and not refused:
            lines.append(f"{question.id}: answered a question it should refuse")
        if question.type != "refuse" and refused:
            lines.append(f"{question.id}: refused a question it should answer. {record['missing']}")
        lines += [f"{question.id}: a lookup failed. {error}" for error in record["tool_errors"]]
        evidence = {item["id"]: evidence_from_json(item) for item in record["evidence"]}
        for claim in record["claims"]:
            problems = check_claim(Claim(claim["text"], tuple(claim["evidence_ids"])), evidence, question.text)
            lines += [f'{question.id}: a saved claim no longer passes. {problem}: "{claim["text"]}"' for problem in problems]
        for number, attempt in enumerate(record["attempts"], 1):
            lines += [
                f'{question.id}: attempt {number}, claim rejected. {"; ".join(claim["problems"])}: '
                f'{claim["evidence_id"]} {claim["sentence"]} "{claim["text"]}"'
                for claim in attempt["claims"]
                if claim["problems"]
            ]
    return lines


def write_report(
    scores: list[Score], failures: list[str], records: dict[str, dict], questions: list[Question], config: Config, path: Path = EVAL_PATH
) -> None:
    """Write EVAL.md. A missed target is shown as missed.

    Args:
        scores: Result of score.
        failures: Result of list_failures.
        records: Saved answers by question ID.
        questions: All 25.
        config: Models and prompts used.
        path: File to write.
    """
    result = {True: "met", False: "**missed**", None: "pending"}
    waiting = [question.id for question in questions if question.id not in records]
    lines = [
        "# Evaluation",
        "",
        f"Run on {datetime.now(timezone.utc):%Y-%m-%d}. {len(records)} of {len(questions)} questions have an answer.",
        *([f"Without an answer: {', '.join(waiting)}."] if waiting else []),
        "",
        "| Measure | Score | Target | Result |",
        "| --- | --- | --- | --- |",
        *(f"| {item.name} | {item.shown} | {item.target} | {result[None if item.met is None else bool(item.met)]} |" for item in scores),
        "",
        "Models and prompts: " + ", ".join(f"{step.name} {step.model} ({step.prompt_version})" for step in config.steps.values()),
        "",
        "## Failures",
        "",
        *([f"- {line}" for line in failures] or ["None."]),
        "",
        "## Answers",
        "",
    ]
    for question in questions:
        if record := records.get(question.id):
            lines += [f"**{question.id}. {question.text}** ({record['status']})", ""]
            lines += [f"- {claim['text']} `{'`, `'.join(claim['evidence_ids'])}`" for claim in record["claims"]]
            lines += [f"- Missing: {record['missing']}"] if record["missing"] else []
            lines += [f"- Expected: {question.expect}", ""]
    write_atomic(path, ("\n".join(lines).rstrip() + "\n").encode())


def build_answers(
    questions: list[Question], records: dict[str, dict], scores: list[Score], run_id: str, previous: dict | None
) -> dict:
    """Build answers.json.

    Args:
        questions: All 25.
        records: Saved answers for all 25.
        scores: Result of score.
        run_id: ID of this run.
        previous: The last answers.json. An approval is kept only while the
            answer stays word for word the same.

    Returns:
        Content that follows #/$defs/answers.

    Raises:
        EvaluationError: A question has no answer, expected passages are not
            set, or no published answer is not_measured.
    """
    if missing := [question.id for question in questions if question.id not in records]:
        raise EvaluationError(f"no answer yet for {', '.join(missing)}")
    passages, numbers, supported, refused = scores
    if passages.value is None or numbers.value is None:
        raise EvaluationError("the passage or number score is missing. Set expected_passages in questions.yaml")
    before = {item["question_id"]: item for item in (previous or {"answers": []})["answers"]}
    answers = []
    for question in [item for item in questions if item.publish and not item.holdout][:MAX_ANSWERS]:
        record = records[question.id]
        entry = {
            "question_id": question.id,
            "question": question.text,
            "status": record["status"],
            "claims": [
                {"text": claim["text"], "receipts": receipts(record, claim), "verdict": "verified"}
                for claim in record["claims"]
            ],
            "missing": record["missing"],
            "model": record["model"],
            "cache_key": record["cache_key"],
            "approved_by": None,
        }
        old = before.get(question.id)
        if old and old | {"approved_by": None} == entry:
            entry["approved_by"] = old["approved_by"]
        answers.append(entry)
    if all(answer["status"] == "answered" for answer in answers):
        raise EvaluationError("no published answer is not_measured")
    return {
        "answers": answers,
        "evaluation": {
            "questions": len(questions),
            "passage_in_top_5": passages.value,
            "numbers_matched": numbers.value,
            "claims_supported": supported.value,
            "refusals_correct": refused.value,
            "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        },
        "metadata": {
            "contract_version": "1.0.0",
            "run_id": run_id,
            "matches": 8,
            "excluded": [EXCLUDED_LABEL],
            "reason": EXCLUDED_REASON,
            "source": "FIFA Training Centre via Worldcup26 (CC BY 4.0), FIFA's match reports, StatsBomb open data, "
            "and the articles each answer cites",
        },
    }


def find_release_problems(path: Path) -> list[str]:
    """Check whether answers.json may be published.

    Args:
        path: The file.

    Returns:
        What still stops it. Empty when Tyler has approved every answer.
    """
    if not path.exists():
        return [f"{path.name} does not exist yet"]
    content = json.loads(path.read_text(encoding="utf-8"))
    try:
        validate(content, "answers")
    except ExportError as error:
        return [str(error)]
    return [f"{item['question_id']} is not approved by Tyler" for item in content["answers"] if not item["approved_by"]]


def _run(paths: Paths, config: Config, questions: list[Question], chosen: list[Question], approved_by: str | None) -> int:
    """Answer the chosen questions, then write every result that can be written."""
    caller = ModelCaller(config, connect(config, approved_by))
    library = Library(read_passages())
    library.build()
    records, errors = run_questions(chosen, Answerer(Tools(paths, library), caller))
    misses = find_passage_misses(chosen, library)
    marks = update_marks(records)
    scores = score(questions, records, misses, marks)
    write_report(scores, list_failures(questions, records, errors, misses, marks), records, questions, config)
    print(f"{len(records)} answers, {caller.calls} new calls, US${caller.spent_today():.2f} spent today. See {EVAL_PATH}")
    for key, reason in errors.items():
        print(f"{key}: {reason}", file=sys.stderr)

    path = paths.output_dir / ANSWERS_NAME
    previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    try:
        answers = build_answers(questions, records, scores, start_run(paths).run_id, previous)
        validate(answers, "answers")
    except (EvaluationError, ExportError) as error:
        print(f"{ANSWERS_NAME} not written: {error}")
    else:
        write_json(path, answers)
    return 1 if errors else 0


def main() -> int:
    """Print the estimate, then run the questions unless this is a dry run.

    Returns:
        Exit code: 0 on success, 1 on failure.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="print the estimate and stop")
    parser.add_argument("--release-check", action="store_true", help="fail unless every answer is approved")
    options = parser.parse_args()
    paths = Paths()
    if options.release_check:
        problems = find_release_problems(paths.output_dir / ANSWERS_NAME)
        print("\n".join(problems) or "Every answer is approved")
        return 1 if problems else 0
    try:
        config = load_config()
        questions, approved_by = load_questions()
        chosen = choose_questions(questions, config)
        typical, most = estimate(config, len(chosen))
        print(f"{len(chosen)} questions, {len(questions) - len(chosen)} holdouts locked. Prompts: {config.prompts_hash}")
        print(
            f"Estimate with nothing saved: about US${typical:.2f}, at most US${most:.2f}. "
            f"Saved answers cost nothing. The run stops at US${config.daily_cap_usd:.2f} a day."
        )
        if options.dry_run:
            print(f"Dry run: no call made. Gate A: {'approved' if approved_by and config.approved_by else 'pending'}")
            return 0
        return _run(paths, config, questions, chosen, approved_by)
    except (ConfigError, EvaluationError, GateError, LibraryError) as error:
        print(f"FAILED: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
