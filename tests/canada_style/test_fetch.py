"""Tests for ai/canada_style/fetch.py. A local folder stands in for GitHub."""

import hashlib
import http.client
import json
import shutil
import urllib.request
from pathlib import Path

import pytest

from ai.canada_style.fetch import RECORD_NAME, SOURCE_COMMIT, SOURCE_URL, TABLES, FetchError, fetch_all, fetch_file
from ai.canada_style.run_log import RunLog

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def remote(tmp_path):
    """A folder holding the source CSVs, reached by file:// URL."""
    folder = tmp_path / "remote"
    folder.mkdir()
    for table in TABLES:
        shutil.copy(FIXTURES / f"{table}.csv", folder)
    return folder


@pytest.fixture
def log(tmp_path):
    """An empty run log."""
    return RunLog(tmp_path / "logs", "run-1", "abc")


def _statuses(log):
    return [json.loads(line)["status"] for line in log.path.read_text().splitlines()]


def test_source_is_pinned():
    """The URL names the exact commit, so the data can't move under us."""
    assert SOURCE_COMMIT == "7cc05cdc046f505939bb27f5097e22f9a2cb8a7d"
    assert SOURCE_COMMIT in SOURCE_URL


def test_files_are_saved_unchanged_and_recorded(tmp_path, remote, log):
    """Bytes match the source, and the record holds url, sha256, bytes and time."""
    raw = tmp_path / "raw"
    fetch_all(raw, log, remote.as_uri())

    record = json.loads((raw / RECORD_NAME).read_text())
    for table in TABLES:
        content = (remote / f"{table}.csv").read_bytes()
        entry = record[f"{table}.csv"]
        assert (raw / f"{table}.csv").read_bytes() == content
        assert entry["sha256"] == hashlib.sha256(content).hexdigest()
        assert entry["bytes"] == len(content)
        assert entry["url"].endswith(f"/{table}.csv")
        assert entry["fetched_at"]
    assert _statuses(log) == ["ok"] * 7


def test_second_run_skips_the_download(tmp_path, remote, log):
    """With the source gone, a second run still succeeds from the saved files."""
    raw = tmp_path / "raw"
    fetch_all(raw, log, remote.as_uri())
    shutil.rmtree(remote)
    fetch_all(raw, log, remote.as_uri())
    assert _statuses(log) == ["ok"] * 7 + ["skipped"] * 7


@pytest.mark.parametrize("edited", ["local", "remote"])
def test_changed_hash_stops_the_run(tmp_path, remote, log, edited):
    """A saved file that was edited, or a source that changed, is an error."""
    raw = tmp_path / "raw"
    fetch_all(raw, log, remote.as_uri())
    if edited == "local":
        (raw / "teams.csv").write_text("team_id,team_name\n")
    else:
        (raw / "teams.csv").unlink()
        (remote / "teams.csv").write_text("team_id,team_name\n")

    with pytest.raises(FetchError, match="teams.csv: sha256 is"):
        fetch_all(raw, log, remote.as_uri())
    assert _statuses(log)[-1] == "failed"


def test_failed_download_is_reported(tmp_path, remote, log):
    """A missing source file stops the run and saves nothing for it."""
    (remote / "matches.csv").unlink()
    with pytest.raises(FetchError, match="could not download"):
        fetch_all(tmp_path / "raw", log, remote.as_uri())
    assert not (tmp_path / "raw" / "matches.csv").exists()


def test_cut_connection_is_reported(tmp_path, monkeypatch):
    """A download that stops part-way is a FetchError, and no part of it is saved."""

    def cut_off(*args, **kwargs):
        raise http.client.IncompleteRead(b"half")

    monkeypatch.setattr(urllib.request, "urlopen", cut_off)
    with pytest.raises(FetchError, match="could not download"):
        fetch_file("https://example.test/report.pdf", tmp_path / "report.pdf")
    assert list(tmp_path.iterdir()) == []
