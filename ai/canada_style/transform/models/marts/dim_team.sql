-- One row per team.
select
    team_id,
    team_name,
    team_set
from {{ ref('stg_teams') }}
