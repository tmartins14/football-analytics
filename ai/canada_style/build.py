"""build — runs fetch, then dbt build, then writes the run manifest.

Usage:
    python -m ai.canada_style.build          # what `make canada` runs
    python -m ai.canada_style.build --docs   # what `make canada-docs` runs
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import jsonschema

from ai.canada_style.fetch import SOURCE_URL, TABLES, FetchError, elapsed_ms, fetch_all, write_atomic
from ai.canada_style.run_log import RunLog

PROJECT_DIR = Path(__file__).resolve().parent
TRANSFORM_DIR = PROJECT_DIR / "transform"
SCHEMA_PATH = PROJECT_DIR / "contracts" / "canada.schema.json"
CONTROL_VALUES_PATH = PROJECT_DIR / "contracts" / "control_values.json"
# CSVs fetch_paris.py writes to data/paris_2024/. They are committed.
PARIS_TABLES = ("matches", "teams", "team_metrics")
# CSVs moments/key_moment.py writes to data/goal_moments/. They are committed.
MOMENT_TABLES = ("goals", "goal_actions", "goal_moments")
MANIFEST_NAME = "run_manifest.json"
FIFA_CHECK_NAME = "fifa_check.json"

# CSV each checked metric family comes from, for the links in the manifest.
FAMILY_TABLES = {
    "key": "team_key_stats",
    "phase": "team_phases",
    "pressure": "team_defensive_pressure",
    "set_play": "team_set_plays",
}


class BuildError(RuntimeError):
    """dbt failed, or its output is not what the contract allows."""


@dataclass(frozen=True)
class Paths:
    """Where one run reads and writes. Tests point these at a temporary folder."""

    raw_dir: Path = PROJECT_DIR / "data" / "raw"
    database: Path = TRANSFORM_DIR / "canada.duckdb"
    target_dir: Path = TRANSFORM_DIR / "target"
    logs_dir: Path = PROJECT_DIR / "logs"
    output_dir: Path = PROJECT_DIR / "output"
    paris_dir: Path = PROJECT_DIR / "data" / "paris_2024"
    moments_dir: Path = PROJECT_DIR / "data" / "goal_moments"


def start_run(paths: Paths) -> RunLog:
    """Open a run log with a new run ID.

    Args:
        paths: Where the run writes.

    Returns:
        The run log, holding the run ID and git commit.
    """
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=PROJECT_DIR, capture_output=True, text=True, check=True
    ).stdout.strip()
    return RunLog(paths.logs_dir, f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-{commit[:7]}", commit)


def run_dbt(paths: Paths, *args: str) -> tuple[int, list[dict]]:
    """Run one dbt command.

    Args:
        paths: Where the run reads and writes.
        *args: The dbt command and its options, such as "build".

    Returns:
        dbt's exit code and the results list from its run_results.json. The
        list is empty if dbt stopped before running anything.
    """
    results_path = paths.target_dir / "run_results.json"
    results_path.unlink(missing_ok=True)
    variables = {
        "raw_dir": str(paths.raw_dir),
        "paris_dir": str(paths.paris_dir),
        "moments_dir": str(paths.moments_dir),
        "control_values_path": str(CONTROL_VALUES_PATH),
        "fifa_check_path": str(paths.output_dir / FIFA_CHECK_NAME),
    }
    command = [
        str(Path(sys.executable).with_name("dbt")),
        *args,
        *("--project-dir", str(TRANSFORM_DIR)),
        *("--profiles-dir", str(TRANSFORM_DIR)),
        *("--target-path", str(paths.target_dir)),
        *("--log-path", str(paths.logs_dir / "dbt")),
        *("--vars", json.dumps(variables)),
    ]
    environment = {**os.environ, "CANADA_DUCKDB_PATH": str(paths.database)}
    exit_code = subprocess.run(command, env=environment, check=False).returncode
    if not results_path.exists():
        return exit_code, []
    return exit_code, json.loads(results_path.read_text(encoding="utf-8"))["results"]


def count_tests(results: list[dict]) -> dict[str, int]:
    """Count test results by outcome.

    Args:
        results: Results list from dbt's run_results.json.

    Returns:
        Counts under passed, failed and skipped.
    """
    counts = {"passed": 0, "failed": 0, "skipped": 0}
    for result in results:
        if result["unique_id"].startswith("test."):
            counts[{"pass": "passed", "skipped": "skipped"}.get(result["status"], "failed")] += 1
    return counts


def query(database: Path, sql: str) -> list[tuple]:
    """Run a read-only query.

    Args:
        database: DuckDB file built by dbt.
        sql: Query to run.

    Returns:
        All rows.
    """
    with duckdb.connect(str(database), read_only=True) as connection:
        return connection.execute(sql).fetchall()


def conflicts_from_check(check: dict | None) -> list[dict[str, str]]:
    """List each CSV value that differs from FIFA's PDF.

    Args:
        check: Content of fifa_check.json, or None if the check has not run.

    Returns:
        Entries for the manifest's conflicts field.
    """
    return [
        {
            "what": f"{row['match_id']} {row['team_id']} {row['metric_id']}",
            "used": str(row["csv_value"]),
            "other": str(row["pdf_value"]),
            "used_url": f"{SOURCE_URL}/{FAMILY_TABLES[row['metric_id'].split('.')[0]]}.csv",
            "other_url": f"{row['source_url']}#page={row['page']}",
        }
        for row in (check or {"rows": []})["rows"]
        if row["result"] == "mismatch"
    ]


def pending_items(database: Path, check: dict | None) -> list[str]:
    """List what is still open.

    Args:
        database: DuckDB file built by dbt.
        check: Content of fifa_check.json, or None if the check has not run.

    Returns:
        One sentence per item.
    """
    pending = []
    [(undefined,)] = query(database, "select count(*) from dim_metric where definition_status = 'pending'")
    if undefined:
        pending.append(f"{undefined} metric definitions have not been checked against FIFA's wording")
    if check is None:
        pending.append("The facts table has not been compared with FIFA's PDFs")
    else:
        pending.extend(
            f"{row['metric_id']} for {row['team_id']} in {row['match_id']} could not be read from FIFA's PDF"
            for row in check["rows"]
            if row["result"] == "unreadable"
        )
    return pending


def read_fifa_check(output_dir: Path) -> dict | None:
    """Read the last comparison with FIFA's PDFs.

    Args:
        output_dir: Folder holding fifa_check.json.

    Returns:
        Its content, or None if the check has not run.
    """
    path = output_dir / FIFA_CHECK_NAME
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def write_json(path: Path, content: dict) -> None:
    """Write an output file in one move.

    Args:
        path: File to write.
        content: JSON content.
    """
    write_atomic(path, (json.dumps(content, indent=2, ensure_ascii=False) + "\n").encode())


def write_manifest(output_dir: Path, manifest: dict) -> None:
    """Check the manifest against the contract, then write it.

    Args:
        output_dir: Folder for run_manifest.json.
        manifest: Content that follows #/$defs/run_manifest.

    Raises:
        BuildError: The manifest breaks the contract. Nothing is written.
    """
    definitions = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))["$defs"]
    try:
        jsonschema.validate(manifest, {"$ref": "#/$defs/run_manifest", "$defs": definitions})
    except jsonschema.ValidationError as error:
        raise BuildError(f"{MANIFEST_NAME} breaks the contract: {error.message}") from error
    write_json(output_dir / MANIFEST_NAME, manifest)


def _hash_inputs(paths: Paths) -> str:
    """Hash the World Cup, Paris 2024 and goal CSVs together."""
    combined = hashlib.sha256()
    files = [paths.raw_dir / f"{table}.csv" for table in TABLES]
    files += [paths.paris_dir / f"{table}.csv" for table in PARIS_TABLES]
    files += [paths.moments_dir / f"{table}.csv" for table in MOMENT_TABLES]
    for file in files:
        combined.update(file.read_bytes())
    return combined.hexdigest()


def transform(paths: Paths, log: RunLog, exclude: tuple[str, ...] = ("tag:release",)) -> dict:
    """Run dbt build, log every model and failed test, and write the manifest.

    Args:
        paths: Where the run reads and writes.
        log: Run log to write to.
        exclude: dbt selectors to leave out. The fixtures also leave out tag:full_data.

    Returns:
        The manifest that was written.

    Raises:
        BuildError: dbt failed or the manifest breaks the contract. The last
            good manifest is left as it was.
    """
    started = time.monotonic()
    input_hash = _hash_inputs(paths)
    paths.database.parent.mkdir(parents=True, exist_ok=True)
    exit_code, results = run_dbt(paths, "build", "--exclude", *exclude)
    tests = count_tests(results)

    for result in results:
        kind, _, name = result["unique_id"].split(".")[:3]
        passed = result["status"] in ("success", "pass")
        if kind == "test" and passed:
            continue
        rows_out = query(paths.database, f'select count(*) from "{name}"')[0][0] if passed else None
        log.log(
            f"dbt.{kind}.{name}",
            "ok" if passed else "skipped" if result["status"] == "skipped" else "failed",
            input_hash=input_hash,
            rows_out=rows_out,
            duration_ms=round(result["execution_time"] * 1000),
            reason=None if passed else result["message"] or "an earlier step failed",
        )

    summary = f"tests passed {tests['passed']}, failed {tests['failed']}, skipped {tests['skipped']}"
    if exit_code != 0:
        log.log("dbt.build", "failed", input_hash=input_hash, duration_ms=elapsed_ms(started), reason=summary)
        raise BuildError(f"dbt build failed: {summary}. See {log.path}")

    [(rows_in, rows_rejected)] = query(
        paths.database, "select count(*), count(reject_reason) from stg_team_metrics"
    )
    families = query(
        paths.database,
        "select split_part(metric_id, '.', 1), count(*) from fct_team_match_metric group by 1 order by 1",
    )
    rejected = query(paths.database, "select reason, count(*) from rejected_rows group by 1 order by 1")
    log.log(
        "dbt.build",
        "ok",
        input_hash=input_hash,
        rows_in=rows_in,
        rows_out=sum(rows for _, rows in families),
        rows_rejected=rows_rejected,
        duration_ms=elapsed_ms(started),
        reason=summary,
    )

    check = read_fifa_check(paths.output_dir)
    manifest = {
        "contract_version": "1.0.0",
        "run_id": log.run_id,
        "commit": log.commit,
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rows_by_family": dict(families),
        "rejected": [{"reason": reason, "rows": rows} for reason, rows in rejected],
        "tests": tests,
        "conflicts": conflicts_from_check(check),
        "pending": pending_items(paths.database, check),
    }
    try:
        write_manifest(paths.output_dir, manifest)
    except BuildError as error:
        log.log("manifest", "failed", reason=str(error))
        raise
    log.log("manifest", "ok")
    return manifest


def main() -> int:
    """Run the pipeline, or build the dbt docs with --docs.

    Returns:
        Exit code: 0 on success, 1 on failure.
    """
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--docs", action="store_true", help="build the dbt docs site from the last run")
    paths = Paths()
    if parser.parse_args().docs:
        exit_code, _ = run_dbt(paths, "docs", "generate", "--static")
        print(f"Open {paths.target_dir / 'static_index.html'}")
        return exit_code

    log = start_run(paths)
    try:
        fetch_all(paths.raw_dir, log)
        manifest = transform(paths, log)
    except (FetchError, BuildError) as error:
        print(f"FAILED: {error}", file=sys.stderr)
        return 1
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    print(f"Run log: {log.path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
