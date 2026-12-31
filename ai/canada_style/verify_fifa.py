"""verify_fifa — compares the facts table with FIFA's own match reports.

Downloads the PDFs for Canada's five matches, reads four metrics for both teams
and writes output/fifa_check.json. `make canada-verify` runs it after `make canada`.
"""

import json
import sys
import time
from collections import Counter

from ai.canada_style import fifa_pdf
from ai.canada_style.build import (
    FIFA_CHECK_NAME,
    MANIFEST_NAME,
    BuildError,
    Paths,
    conflicts_from_check,
    pending_items,
    query,
    run_dbt,
    start_run,
    write_json,
    write_manifest,
)
from ai.canada_style.fetch import FetchError, elapsed_ms, fetch_file

METRIC_READERS = {
    "key.possession": fifa_pdf.read_possession,
    "phase.out_of_possession.high_press": lambda pages, teams: fifa_pdf.read_phase(pages, teams, "High Press"),
    "pressure.total_pressures": fifa_pdf.read_total_pressures,
    "set_play.summary.total_corners": fifa_pdf.read_total_corners,
}


def check_match(match_id: str, source_url: str, teams: dict[str, str], facts: dict, pages: list[str]) -> list[dict]:
    """Compare one report with the facts table.

    Args:
        match_id: Match key.
        source_url: Link to the report.
        teams: Team name to team_id for the two teams.
        facts: (match_id, team_id, metric_id) to the value in the facts table.
        pages: Text of every page of the report.

    Returns:
        One row per metric and team. result is match, mismatch or unreadable.
    """
    printed_teams = fifa_pdf.read_teams(pages)
    rows = []
    for metric_id, read in METRIC_READERS.items():
        # Without both names, the code can't tell whose number is whose.
        known = printed_teams is not None and set(printed_teams) == set(teams)
        readings = read(pages, printed_teams) if known else {}
        for name, team_id in teams.items():
            reading = readings.get(name)
            csv_value = facts.get((match_id, team_id, metric_id))
            if reading is None:
                result = "unreadable"
            else:
                result = "match" if reading.value == csv_value else "mismatch"
            rows.append(
                {
                    "match_id": match_id,
                    "team_id": team_id,
                    "metric_id": metric_id,
                    "csv_value": csv_value,
                    "pdf_value": reading.value if reading else None,
                    "page": reading.page if reading else None,
                    "result": result,
                    "source_url": source_url,
                }
            )
    return rows


def _refresh_manifest(paths: Paths, check: dict) -> None:
    """Bring the manifest's conflicts and pending items up to date with the check."""
    path = paths.output_dir / MANIFEST_NAME
    if path.exists():
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["conflicts"] = conflicts_from_check(check)
        manifest["pending"] = pending_items(paths.database, check)
        write_manifest(paths.output_dir, manifest)


def verify(paths: Paths) -> int:
    """Run the comparison for Canada's matches.

    Args:
        paths: Where the run reads and writes.

    Returns:
        Exit code: 0 if no value differs, 1 otherwise. Unreadable values are
        reported and do not fail the check.
    """
    if not paths.database.exists():
        print("FAILED: no facts table yet. Run `make canada` first.", file=sys.stderr)
        return 1

    log = start_run(paths)
    matches = query(
        paths.database,
        """
        select match_id, source_url, home.team_name, home.team_id, away.team_name, away.team_id
        from dim_match
        inner join dim_team as home on home_team_id = home.team_id
        inner join dim_team as away on away_team_id = away.team_id
        where 'CAN' in (home_team_id, away_team_id)
        order by match_id
        """,
    )
    facts = {
        tuple(key): value
        for *key, value in query(
            paths.database,
            "select match_id, team_id, metric_id, value from fct_team_match_metric where source_id = 'wc26_csv'",
        )
    }

    rows = []
    for match_id, source_url, home_name, home_id, away_name, away_id in matches:
        started = time.monotonic()
        pdf_path = paths.raw_dir / "fifa_reports" / f"{match_id}.pdf"
        try:
            sha256, _ = fetch_file(source_url, pdf_path)
        except FetchError as error:
            log.log(f"verify.{match_id}", "failed", duration_ms=elapsed_ms(started), reason=str(error))
            print(f"FAILED: {error}", file=sys.stderr)
            return 1
        teams = {home_name: home_id, away_name: away_id}
        match_rows = check_match(match_id, source_url, teams, facts, fifa_pdf.extract_pages(pdf_path))
        rows.extend(match_rows)
        counts = Counter(row["result"] for row in match_rows)
        log.log(
            f"verify.{match_id}",
            "failed" if counts["mismatch"] else "ok",
            input_hash=sha256,
            rows_in=len(match_rows),
            rows_out=counts["match"],
            duration_ms=elapsed_ms(started),
            reason=", ".join(f"{result} {count}" for result, count in sorted(counts.items())),
        )

    check = {"rows": rows}
    write_json(paths.output_dir / FIFA_CHECK_NAME, check)
    _refresh_manifest(paths, check)

    for row in rows:
        print(
            f"{row['result']:<10} {row['match_id']} {row['team_id']} {row['metric_id']}"
            f"  csv={row['csv_value']} pdf={row['pdf_value']} page={row['page']}"
        )
    counts = Counter(row["result"] for row in rows)
    print(
        f"{counts['match']} match, {counts['mismatch']} mismatch, {counts['unreadable']} unreadable",
        flush=True,
    )

    exit_code, _ = run_dbt(paths, "test", "--select", "tag:release")
    log.log("verify.dbt_release_tests", "failed" if exit_code else "ok")
    return 1 if exit_code or counts["mismatch"] else 0


def main() -> int:
    """Run the comparison on the real data.

    Returns:
        Exit code.
    """
    try:
        return verify(Paths())
    except BuildError as error:
        print(f"FAILED: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
