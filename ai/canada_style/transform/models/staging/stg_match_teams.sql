-- One row per team in each match. The tests compare it with stg_matches.
select
    match_id,
    team_id,
    home_away,
    score as score_text,
    try_cast(score as integer) as score
from {{ source('worldcup26', 'match_teams') }}
