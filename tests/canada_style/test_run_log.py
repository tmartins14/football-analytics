"""Tests for ai/canada_style/run_log.py."""

import json

from ai.canada_style.run_log import RunLog

FIELDS = [
    "run_id", "step", "commit", "input_hash", "rows_in", "rows_out",
    "rows_rejected", "duration_ms", "status", "reason",
]  # fmt: skip


def test_each_step_is_one_json_line_with_every_field(tmp_path):
    """Steps are appended in order, and fields that don't apply are null."""
    log = RunLog(tmp_path / "logs", "run-1", "abc")
    log.log("first", "ok", rows_out=3)
    log.log("second", "failed", reason="broke")

    lines = (tmp_path / "logs" / "run-1.jsonl").read_text().splitlines()
    first, second = map(json.loads, lines)
    assert list(first) == FIELDS
    assert (first["run_id"], first["commit"], first["step"], first["rows_out"]) == ("run-1", "abc", "first", 3)
    assert first["reason"] is None
    assert (second["step"], second["status"], second["reason"]) == ("second", "failed", "broke")
