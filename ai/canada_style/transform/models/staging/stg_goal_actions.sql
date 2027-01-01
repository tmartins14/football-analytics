-- One row per action before a goal, with types cast.
select
    goal_id,
    action_order::integer as action_order,
    event_id,
    type,
    category,
    by_canada::boolean as by_canada,
    player_name,
    seconds_before_goal::double as seconds_before_goal,
    start_x::double as start_x,
    start_y::double as start_y,
    end_x::double as end_x,
    end_y::double as end_y,
    gain::double as gain,
    label
from {{ source('goal_moments', 'goal_actions') }}
