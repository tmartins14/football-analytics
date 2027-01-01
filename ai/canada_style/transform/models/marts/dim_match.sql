-- One row per match.
with matches as (
    select * from {{ ref('stg_matches') }}
    union all by name
    select * from {{ ref('stg_paris_matches') }}
)

select
    match_id,
    tournament,
    tournament_year,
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
from matches
where not cast_failed
