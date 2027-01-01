-- One row per goal with its key moment, with types cast.
select
    goal_id,
    event_id,
    player_name,
    category,
    gain::double as gain,
    close_call::boolean as close_call,
    runner_up_event_id,
    why,
    off_ball_source,
    visible_players::integer as visible_players,
    opponents_goal_side::integer as opponents_goal_side,
    opponents_bypassed::integer as opponents_bypassed,
    receiver_space::double as receiver_space
from {{ source('goal_moments', 'goal_moments') }}
