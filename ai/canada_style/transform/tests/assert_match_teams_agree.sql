-- match_teams.csv and matches.csv name the same teams and scores for every match.
with from_matches as (
    select match_id, home_team_id as team_id, 'home' as home_away, home_score as score from {{ ref('stg_matches') }}
    union all
    select match_id, away_team_id, 'away', away_score from {{ ref('stg_matches') }}
),

from_match_teams as (
    select match_id, team_id, home_away, score from {{ ref('stg_match_teams') }}
)

(select * from from_matches except select * from from_match_teams)
union all
(select * from from_match_teams except select * from from_matches)
