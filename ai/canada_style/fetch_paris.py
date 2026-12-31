"""fetch_paris — loads the women's Paris 2024 tournament from FIFA's match reports.

Downloads the 26 PDFs, reads them, writes the values to data/paris_2024/ and
rebuilds the facts table. The PDFs stay in data/raw/, which is not in git.

Usage:
    python -m ai.canada_style.fetch_paris    # what `make canada-paris` runs
"""

import csv
import io
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from ai.canada_style import fifa_pdf
from ai.canada_style.build import BuildError, Paths, query, start_run, transform
from ai.canada_style.fetch import FetchError, elapsed_ms, fetch_all, fetch_file, write_atomic
from ai.canada_style.run_log import RunLog

REPORTS_URL = "https://www.fifatrainingcentre.com/media/native/tournaments/olympic-football-tournament"
REPORT_IDS = tuple(str(number) for number in range(134618, 134644))
# The hub links the first report under a name of its own.
REPORT_FILES = {report_id: f"report_{report_id}.pdf" for report_id in REPORT_IDS} | {
    "134618": "report_134618-1.pdf"
}

# FIFA's three-letter codes. The -W keeps women's rows apart from men's.
TEAM_IDS = {
    "Australia": "AUS-W",
    "Brazil": "BRA-W",
    "Canada": "CAN-W",
    "Colombia": "COL-W",
    "France": "FRA-W",
    "Germany": "GER-W",
    "Japan": "JPN-W",
    "New Zealand": "NZL-W",
    "Nigeria": "NGA-W",
    "Spain": "ESP-W",
    "USA": "USA-W",
    "Zambia": "ZAM-W",
}

# Phase as printed, by metric ID. The IDs are the ones the men's rows use.
PHASES = {
    "phase.in_possession.build_up_unopposed": "Build Up Unopposed",
    "phase.in_possession.build_up_opposed": "Build Up Opposed",
    "phase.in_possession.progression": "Progression",
    "phase.in_possession.final_third": "Final Third",
    "phase.in_possession.long_ball": "Long Ball",
    "phase.in_possession.attacking_transition": "Attacking Transition",
    "phase.in_possession.counter_attack": "Counter Attack",
    "phase.in_possession.set_piece": "Set Piece",
    "phase.out_of_possession.high_press": "High Press",
    "phase.out_of_possession.mid_press": "Mid Press",
    "phase.out_of_possession.low_press": "Low Press",
    "phase.out_of_possession.high_block": "High Block",
    "phase.out_of_possession.mid_block": "Mid Block",
    "phase.out_of_possession.low_block": "Low Block",
    "phase.out_of_possession.recovery": "Recovery",
    "phase.out_of_possession.defensive_transition": "Defensive Transition",
    "phase.out_of_possession.counter_press": "Counter-press",
}
KEY_STATS = {
    "key.goals": "Goals",
    "key.crosses": "Crosses",
    "key.forced_turnovers": "Forced Turnovers",
}

# Metrics whose rank out of 12 `make canada-paris` prints.
SHOWN_RANKS = (
    "phase.out_of_possession.high_press",
    "phase.out_of_possession.counter_press",
    "phase.in_possession.attacking_transition",
    "phase.in_possession.counter_attack",
    "key.goals",
)


class ReportError(RuntimeError):
    """A report's title can't be read, so its numbers can't be given to a team."""


def fetch_reports(reports_dir: Path, log: RunLog, base_url: str = REPORTS_URL) -> dict[str, str]:
    """Fetch every report, logging one step per file.

    Args:
        reports_dir: Folder for the PDFs. Their hashes are recorded beside them.
        log: Run log to write to.
        base_url: Folder URL the reports sit under.

    Returns:
        "ok" for each report that was downloaded, "skipped" for each already there.

    Raises:
        FetchError: A download failed or a hash changed. The failure is logged first.
    """
    statuses = {}
    for report_id, file_name in REPORT_FILES.items():
        started = time.monotonic()
        try:
            sha256, status = fetch_file(f"{base_url}/{file_name}", reports_dir / file_name)
        except FetchError as error:
            log.log(f"fetch.paris.{report_id}", "failed", duration_ms=elapsed_ms(started), reason=str(error))
            raise
        statuses[report_id] = status
        log.log(
            f"fetch.paris.{report_id}",
            status,
            input_hash=sha256,
            duration_ms=elapsed_ms(started),
            reason="already downloaded, hash matches" if status == "skipped" else None,
        )
    return statuses


def parse_report(report_id: str, pages: list[str], labels: fifa_pdf.ShapeLabels) -> tuple[dict, list[dict]]:
    """Turn one report into a match row and its metric rows.

    Args:
        report_id: FIFA's report number, used as the match ID.
        pages: Text of every page.
        labels: Shape labels from fifa_pdf.extract_shape_labels.

    Returns:
        The match row, and one row per team and metric. A number that can't be
        read has an empty value and page.

    Raises:
        ReportError: The match details or a team name can't be read.
    """
    info = fifa_pdf.read_match_info(pages)
    if info is None:
        raise ReportError(f"report {report_id}: match details on page 1 or the key statistics page can't be read")
    unknown = [name for name in info.teams if name not in TEAM_IDS]
    if unknown:
        raise ReportError(f"report {report_id}: page 1 names unknown teams {unknown}")

    home, away = info.teams
    match = {
        "match_id": report_id,
        "match_number": info.match_number,
        "date": info.match_date,
        "kickoff": info.kickoff,
        "stage": info.stage,
        "venue": info.venue,
        "home_team_id": TEAM_IDS[home],
        "away_team_id": TEAM_IDS[away],
        "home_score": info.scores[0],
        "away_score": info.scores[1],
        "source_url": f"{REPORTS_URL}/{REPORT_FILES[report_id]}",
    }

    total, direct = fifa_pdf.read_key_stat_pressures(pages, info.teams)
    readings = {
        ("key.possession", "%"): fifa_pdf.read_possession(pages, info.teams),
        **{(metric, "count"): fifa_pdf.read_key_stat(pages, info.teams, name) for metric, name in KEY_STATS.items()},
        **{(metric, "%"): fifa_pdf.read_phase(pages, info.teams, name) for metric, name in PHASES.items()},
        ("pressure.total_pressures", "count"): total,
        ("pressure.direct_pressures", "count"): direct,
    }
    shapes = {team: fifa_pdf.read_shape(pages, labels, team) for team in info.teams}
    for block, part in shapes[home]:
        readings[f"shape.{block}.{part}", "m"] = {team: shapes[team][block, part] for team in info.teams}

    rows = [
        {
            "match_id": report_id,
            "team_id": TEAM_IDS[team],
            "metric_id": metric_id,
            "value": f"{reading.value:g}" if reading else "",
            "unit": unit,
            "source_page": reading.page if reading else "",
        }
        for (metric_id, unit), by_team in readings.items()
        for team, reading in by_team.items()
    ]
    return match, rows


def _read_report(report_id: str, pdf_path: Path) -> tuple[dict, list[dict]]:
    """Extract and parse one PDF. Runs in a worker process."""
    pages = fifa_pdf.extract_pages(pdf_path)
    return parse_report(report_id, pages, fifa_pdf.extract_shape_labels(pdf_path, pages))


def _write_csv(path: Path, rows: list[dict]) -> None:
    """Write rows as CSV in one move."""
    text = io.StringIO()
    writer = csv.DictWriter(text, rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    write_atomic(path, text.getvalue().encode())


def parse_reports(reports_dir: Path, paris_dir: Path, log: RunLog) -> None:
    """Read every report and write matches.csv, teams.csv and team_metrics.csv.

    Args:
        reports_dir: Folder holding the PDFs.
        paris_dir: Folder for the CSVs.
        log: Run log to write to.

    Raises:
        ReportError: At least one report can't be tied to its teams. No CSV is written.
    """
    started = time.monotonic()
    matches, metrics, errors = [], [], []
    with ProcessPoolExecutor() as pool:
        jobs = {
            report_id: pool.submit(_read_report, report_id, reports_dir / file_name)
            for report_id, file_name in REPORT_FILES.items()
        }
        for report_id, job in jobs.items():
            try:
                match, rows = job.result()
            except ReportError as error:
                log.log(f"parse.paris.{report_id}", "failed", reason=str(error))
                errors.append(str(error))
                continue
            matches.append(match)
            metrics.extend(rows)
            unread = [f"{row['team_id']} {row['metric_id']}" for row in rows if row["value"] == ""]
            log.log(
                f"parse.paris.{report_id}",
                "ok",
                rows_in=len(rows),
                rows_out=len(rows) - len(unread),
                rows_rejected=len(unread),
                reason=f"unreadable: {', '.join(unread)}" if unread else None,
            )
    if errors:
        raise ReportError("; ".join(errors))

    _write_csv(paris_dir / "matches.csv", matches)
    _write_csv(paris_dir / "teams.csv", [{"team_id": key, "team_name": name} for name, key in TEAM_IDS.items()])
    _write_csv(paris_dir / "team_metrics.csv", metrics)
    log.log("parse.paris", "ok", rows_out=len(metrics), duration_ms=elapsed_ms(started))


def rank_canada(database: Path) -> list[tuple[str, float, int, int]]:
    """Rank Canada among the Paris 2024 teams by average per match, highest first.

    A metric is ranked only if it was read for both teams in every match. Ties
    share the better rank.

    Args:
        database: DuckDB file built by dbt.

    Returns:
        Metric ID, Canada's average, rank and number of teams for each ranked metric.
    """
    return query(
        database,
        """
        with facts as (
            select * from fct_team_match_metric where source_id = 'fifa_pdf_oft24'
        ),
        complete as (
            select metric_id from facts group by metric_id
            having count(*) = 2 * (select count(*) from dim_match where source_id = 'fifa_pdf_oft24')
        ),
        averages as (
            select metric_id, team_id, avg(value) as average
            from facts inner join complete using (metric_id)
            group by metric_id, team_id
        ),
        ranked as (
            select
                *,
                rank() over (partition by metric_id order by average desc) as place,
                count(*) over (partition by metric_id) as teams
            from averages
        )
        select metric_id, average, place, teams from ranked where team_id = 'CAN-W' order by metric_id
        """,
    )


def main() -> int:
    """Fetch, read and build, then print Canada's ranks.

    Returns:
        Exit code: 0 on success, 1 on failure.
    """
    paths = Paths()
    reports_dir = paths.raw_dir / "paris_2024"
    log = start_run(paths)
    try:
        fetch_all(paths.raw_dir, log)
        statuses = Counter(fetch_reports(reports_dir, log).values())
        print(f"Reports: {statuses['ok']} downloaded, {statuses['skipped']} already there", flush=True)
        parse_reports(reports_dir, paths.paris_dir, log)
        transform(paths, log)
    except (FetchError, ReportError, BuildError) as error:
        print(f"FAILED: {error}", file=sys.stderr)
        return 1

    [(unread,)] = query(paths.database, "select count(*) from rejected_rows where source_id = 'fifa_pdf_oft24'")
    print(f"Rejected rows: {unread}")
    ranks = {metric_id: rest for metric_id, *rest in rank_canada(paths.database)}
    print("Canada women, Paris 2024, average per match:")
    for metric_id in SHOWN_RANKS:
        if metric_id in ranks:
            average, place, teams = ranks[metric_id]
            print(f"  {metric_id:<45} {average:6.2f}  rank {place} of {teams}")
        else:
            print(f"  {metric_id:<45} not ranked: not read for every team in every match")
    print(f"Run log: {log.path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
