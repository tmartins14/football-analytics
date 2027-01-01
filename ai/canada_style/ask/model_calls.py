"""model_calls — the only way to reach a model: gate, price, daily cap and call log.

Every call is logged to `cache/ops_model_call.jsonl`, one line each, with its cost. The
cap is counted from that file, so it is in git with the saved answers.
"""

import hashlib
import json
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import jsonschema
import yaml

from ai.canada_style.ask.index import ASK_DIR
from ai.canada_style.fetch import elapsed_ms

CONFIG_PATH = ASK_DIR / "config.yaml"
PROMPTS_DIR = ASK_DIR / "prompts"
CACHE_DIR = ASK_DIR / "cache"
LOG_NAME = "ops_model_call.jsonl"
STEPS = ("plan", "draft", "judge")
TOKENS_PER_PRICE = 1_000_000
# Room for the instructions the API adds so that a reply follows a schema.
FORMAT_TOKENS = 1_000


class ConfigError(RuntimeError):
    """config.yaml can't be used, for example because a price is missing."""


class GateError(RuntimeError):
    """A real call was asked for before Tyler approved gate A, or without a key."""


class CapReachedError(RuntimeError):
    """The next call could pass the daily cap, so it was not made."""


class ModelCallError(RuntimeError):
    """A call failed, was refused or gave an answer that can't be read."""


@dataclass(frozen=True)
class Step:
    """One kind of call: its model, prompt and limits."""

    name: str
    model: str
    effort: str
    prompt_version: str
    prompt: str
    max_output_tokens: int
    input_price: float
    output_price: float

    def cost(self, input_tokens: int, output_tokens: int) -> float:
        """Price a call.

        Args:
            input_tokens: Tokens sent.
            output_tokens: Tokens received, including thinking.

        Returns:
            US dollars.
        """
        return (input_tokens * self.input_price + output_tokens * self.output_price) / TOKENS_PER_PRICE


@dataclass(frozen=True)
class Config:
    """Everything in config.yaml, with the prompts read in."""

    approved_by: str | None
    daily_cap_usd: float
    steps: dict[str, Step]
    frozen_prompts: str | None

    @property
    def prompts_hash(self) -> str:
        """Hash of the three prompts and the models they go to."""
        content = [[step.name, step.model, step.effort, step.prompt] for step in self.steps.values()]
        return hashlib.sha256(json.dumps(content).encode()).hexdigest()


@dataclass(frozen=True)
class Request:
    """What is sent to a model."""

    step: Step
    user: str
    schema: dict


@dataclass(frozen=True)
class Reply:
    """What came back, before it is read."""

    text: str
    stop_reason: str
    input_tokens: int
    output_tokens: int


Sender = Callable[[Request], Reply]


def load_config(path: Path = CONFIG_PATH, prompts_dir: Path = PROMPTS_DIR) -> Config:
    """Read config.yaml and the prompts it names.

    Args:
        path: The YAML file.
        prompts_dir: Folder with one file per prompt version.

    Returns:
        The settings.

    Raises:
        ConfigError: The cap or a price is missing or not above zero.
    """
    content = yaml.safe_load(path.read_text(encoding="utf-8"))
    cap = content.get("daily_cap_usd")
    if not isinstance(cap, int | float) or cap <= 0:
        raise ConfigError("daily_cap_usd is missing")
    steps = {}
    for name in STEPS:
        step = content["steps"][name]
        model = content["models"][step["model"]]
        price = (content.get("prices") or {}).get(model["id"]) or {}
        for key in ("input", "output"):
            if not isinstance(price.get(key), int | float) or price[key] <= 0:
                raise ConfigError(f"{model['id']} has no {key} price, so nothing can run")
        if not price.get("source") or not price.get("checked"):
            raise ConfigError(f"{model['id']}: the price needs a source page and a date")
        steps[name] = Step(
            name=name,
            model=model["id"],
            effort=model["effort"],
            prompt_version=step["prompt"],
            prompt=(prompts_dir / f"{step['prompt']}.md").read_text(encoding="utf-8"),
            max_output_tokens=step["max_output_tokens"],
            input_price=price["input"],
            output_price=price["output"],
        )
    return Config(content.get("approved_by"), float(cap), steps, content.get("frozen_prompts"))


def connect(config: Config, questions_approved_by: str | None) -> Sender:
    """Open the real connection to Anthropic's API.

    Args:
        config: The settings, with their approval.
        questions_approved_by: The approval in questions.yaml.

    Returns:
        A function that sends one request.

    Raises:
        GateError: Tyler has not approved both files, or no key is set.
    """
    if config.approved_by != "Tyler" or questions_approved_by != "Tyler":
        raise GateError(
            "Gate A is not approved. Tyler has to set approved_by in questions.yaml and config.yaml "
            "before the first real call"
        )
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise GateError("ANTHROPIC_API_KEY is not set")
    import anthropic

    # No automatic retries: each attempt could cost money, and the cap has to see it first.
    client = anthropic.Anthropic(max_retries=0, timeout=300)

    def send(request: Request) -> Reply:
        try:
            response = client.messages.create(
                model=request.step.model,
                max_tokens=request.step.max_output_tokens,
                system=request.step.prompt,
                messages=[{"role": "user", "content": request.user}],
                output_config={
                    "effort": request.step.effort,
                    "format": {"type": "json_schema", "schema": request.schema},
                },
            )
        except anthropic.APIError as error:
            raise ModelCallError(f"{type(error).__name__}: {error.message}") from error
        usage = response.usage
        return Reply(
            text="".join(block.text for block in response.content if block.type == "text"),
            stop_reason=response.stop_reason or "",
            input_tokens=usage.input_tokens
            + (usage.cache_creation_input_tokens or 0)
            + (usage.cache_read_input_tokens or 0),
            output_tokens=usage.output_tokens,
        )

    return send


class ModelCaller:
    """Makes calls under the daily cap and logs each one."""

    def __init__(self, config: Config, send: Sender, cache_dir: Path = CACHE_DIR) -> None:
        self.config = config
        self.send = send
        self.log_path = cache_dir / LOG_NAME
        self.calls = 0

    def spent_today(self) -> float:
        """Add up today's logged cost, by UTC date.

        Returns:
            US dollars.
        """
        if not self.log_path.exists():
            return 0.0
        today = datetime.now(timezone.utc).date().isoformat()
        rows = (json.loads(line) for line in self.log_path.read_text(encoding="utf-8").splitlines())
        return sum(row["cost_usd"] for row in rows if row["called_at"].startswith(today))

    def call(self, question_id: str, step_name: str, user: str, schema: dict, evidence_ids: list[str]) -> dict:
        """Make one call, unless it could pass the cap.

        Args:
            question_id: The question this call belongs to.
            step_name: plan, draft or judge.
            user: The message. The prompt file is sent as the system text.
            schema: JSON schema the reply must follow.
            evidence_ids: What the model was shown, for the log.

        Returns:
            The reply, read as JSON.

        Raises:
            CapReachedError: The call could pass the cap. Nothing was sent.
            ModelCallError: The call failed or the reply can't be used. Its
                cost is logged.
        """
        step = self.config.steps[step_name]
        # A token holds at least one byte, so this is the most the call can cost.
        size = len((step.prompt + user + json.dumps(schema)).encode()) + FORMAT_TOKENS
        most = step.cost(size, step.max_output_tokens)
        spent = self.spent_today()
        if spent + most > self.config.daily_cap_usd:
            raise CapReachedError(
                f"Stopped before a {step_name} call for {question_id}: US${spent:.2f} is spent today, the call could "
                f"cost US${most:.2f}, and the cap is US${self.config.daily_cap_usd:.2f}"
            )
        started = time.monotonic()
        called_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.calls += 1
        reply, verdict = None, "failed: stopped before a reply"
        try:
            reply = self.send(Request(step, user, schema))
            if reply.stop_reason != "end_turn":
                raise ModelCallError(f"the model stopped with {reply.stop_reason}")
            content = json.loads(reply.text)
            jsonschema.validate(content, schema)
            verdict = "ok"
            if step_name == "judge":
                verdict = "supported" if content["supported"] else f"not supported: {content['reason']}"
        except (ModelCallError, json.JSONDecodeError, jsonschema.ValidationError) as error:
            reason = str(error).splitlines()[0]
            verdict = f"failed: {reason}"
            raise ModelCallError(f"{step_name} call for {question_id} failed: {reason}") from error
        finally:
            line = {
                "called_at": called_at,
                "question_id": question_id,
                "step": step_name,
                "model": step.model,
                "prompt_version": step.prompt_version,
                "evidence_ids": evidence_ids,
                "input_tokens": reply.input_tokens if reply else None,
                "output_tokens": reply.output_tokens if reply else None,
                # A call that broke may still be billed, so it counts at the most it could cost.
                "cost_usd": round(step.cost(reply.input_tokens, reply.output_tokens) if reply else most, 6),
                "duration_ms": elapsed_ms(started),
                "verdict": verdict,
            }
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as file:
                file.write(json.dumps(line, ensure_ascii=False) + "\n")
        return content
