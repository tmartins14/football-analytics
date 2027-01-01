"""fetch — downloads the source CSVs at a pinned commit and records their hashes."""

import csv
import hashlib
import http.client
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from ai.canada_style.run_log import RunLog

SOURCE_COMMIT = "7cc05cdc046f505939bb27f5097e22f9a2cb8a7d"
SOURCE_URL = f"https://raw.githubusercontent.com/Alamyy/Worldcup26/{SOURCE_COMMIT}/data/csv"
TABLES = (
    "matches",
    "teams",
    "match_teams",
    "team_key_stats",
    "team_phases",
    "team_defensive_pressure",
    "team_set_plays",
)
RECORD_NAME = "_sources.json"
TIMEOUT_SECONDS = 120


class FetchError(RuntimeError):
    """A download failed, or a file is not the one recorded earlier."""


def read_record(directory: Path) -> dict[str, dict]:
    """Read the record of earlier downloads.

    Args:
        directory: Folder holding the files and their _sources.json.

    Returns:
        File name to its url, sha256, bytes and fetched_at. Empty before the first download.
    """
    path = directory / RECORD_NAME
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def write_atomic(path: Path, content: bytes) -> None:
    """Write a file in one move, so a crash never leaves half a file.

    Args:
        path: File to write.
        content: Full content of the file.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(content)
    os.replace(temporary, path)


def _download(url: str) -> bytes:
    """Read a URL, turning network errors into FetchError."""
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; python-urllib)"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return response.read()
    # HTTPException covers a connection cut part-way through a file.
    except (urllib.error.URLError, TimeoutError, http.client.HTTPException) as error:
        raise FetchError(f"could not download {url}: {error}") from error


def fetch_file(url: str, path: Path) -> tuple[str, str]:
    """Make sure a file is present and is the one recorded earlier.

    Args:
        url: Where the file comes from.
        path: Where to save it. The record sits in the same folder.

    Returns:
        The file's sha256, and "ok" if it was downloaded or "skipped" if it was already there.

    Raises:
        FetchError: The download failed, or the hash differs from the last recorded one.
    """
    record = read_record(path.parent)
    known = record.get(path.name)

    if known and path.exists() and known["url"] == url:
        content, status = path.read_bytes(), "skipped"
    else:
        content, status = _download(url), "ok"

    sha256 = hashlib.sha256(content).hexdigest()
    if known and known["sha256"] != sha256:
        raise FetchError(
            f"{path.name}: sha256 is {sha256}, but {known['sha256']} was recorded on {known['fetched_at']}. "
            f"If the change is expected, delete {path.parent} and run again."
        )

    if status == "ok":
        write_atomic(path, content)
        record[path.name] = {
            "url": url,
            "sha256": sha256,
            "bytes": len(content),
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        write_atomic(path.parent / RECORD_NAME, json.dumps(record, indent=2).encode())
    return sha256, status


def fetch_all(raw_dir: Path, log: RunLog, base_url: str = SOURCE_URL) -> None:
    """Fetch every source CSV, logging one step per file.

    Args:
        raw_dir: Folder for the CSVs.
        log: Run log to write to.
        base_url: Folder URL the CSVs sit under.

    Raises:
        FetchError: A download failed or a hash changed. The failure is logged first.
    """
    for table in TABLES:
        started = time.monotonic()
        path = raw_dir / f"{table}.csv"
        try:
            sha256, status = fetch_file(f"{base_url}/{table}.csv", path)
        except FetchError as error:
            log.log(f"fetch.{table}", "failed", duration_ms=elapsed_ms(started), reason=str(error))
            raise
        log.log(
            f"fetch.{table}",
            status,
            input_hash=sha256,
            rows_out=count_rows(path),
            duration_ms=elapsed_ms(started),
            reason="already downloaded, hash matches" if status == "skipped" else None,
        )


def count_rows(path: Path) -> int:
    """Count the data rows of a CSV.

    Args:
        path: CSV with a header line.

    Returns:
        Number of rows after the header.
    """
    with path.open(newline="", encoding="utf-8") as file:
        return sum(1 for _ in csv.reader(file)) - 1


def elapsed_ms(started: float) -> int:
    """Milliseconds since a time.monotonic() reading.

    Args:
        started: The earlier reading.

    Returns:
        Whole milliseconds.
    """
    return round((time.monotonic() - started) * 1000)
