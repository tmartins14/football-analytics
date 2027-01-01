-- One row per match.
select
    match_id,
    match_number,
    match_date,
    kickoff,
    stage,
    venue,
    home_team_id,
    away_team_id,
    home_score,
    away_score,
    penalty_result,
    source_url,
    source_id
from {{ ref('stg_matches') }}
where not cast_failed
