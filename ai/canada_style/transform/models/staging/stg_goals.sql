-- One row per goal, with types cast. Python wrote these values, so a failed cast stops the build.
select
    goal_id,
    match_id,
    case team when 'men' then 'CAN' when 'women' then 'CAN-W' end as team_id,
    opponent,
    competition,
    scorer,
    own_goal::boolean as own_goal,
    minute::integer as minute,
    start_type,
    seconds_in_possession::double as seconds_in_possession,
    source_url,
    'statsbomb_open' as source_id
from {{ source('goal_moments', 'goals') }}
