"""run_log — writes one JSON line per pipeline step to logs/<run_id>.jsonl."""

import json
from pathlib import Path


class RunLog:
    """Appends steps of one pipeline run to a JSON Lines file."""

    def __init__(self, logs_dir: Path, run_id: str, commit: str) -> None:
        self.run_id = run_id
        self.commit = commit
        self.path = Path(logs_dir) / f"{run_id}.jsonl"

    def log(
        self,
        step: str,
        status: str,
        *,
        input_hash: str | None = None,
        rows_in: int | None = None,
        rows_out: int | None = None,
        rows_rejected: int | None = None,
        duration_ms: int | None = None,
        reason: str | None = None,
    ) -> None:
        """Append one step.

        Args:
            step: Name of the step, such as "fetch.matches".
            status: "ok", "skipped" or "failed".
            input_hash: sha256 of what the step read.
            rows_in: Rows read, where the step reads rows.
            rows_out: Rows written, where the step writes rows.
            rows_rejected: Rows kept out, where the step can reject rows.
            duration_ms: Time taken in milliseconds.
            reason: Why the step was skipped or failed.
        """
        line = {
            "run_id": self.run_id,
            "step": step,
            "commit": self.commit,
            "input_hash": input_hash,
            "rows_in": rows_in,
            "rows_out": rows_out,
            "rows_rejected": rows_rejected,
            "duration_ms": duration_ms,
            "status": status,
            "reason": reason,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(line, ensure_ascii=False) + "\n")
