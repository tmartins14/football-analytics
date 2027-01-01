-- The key moment is the highest gain among the actions, the later one on a tie, and a
-- close call is a gain under 1.5 times the second. Recomputed here from fct_goal_action.
with ranked as (
    select
        goal_id,
        event_id,
        gain,
        row_number() over (partition by goal_id order by gain desc, action_order desc) as place
    from {{ ref('fct_goal_action') }}
    where gain > 0
),

expected as (
    select
        top.goal_id,
        top.event_id,
        coalesce(top.gain < 1.5 * second.gain, false) as close_call,
        case when top.gain < 1.5 * second.gain then second.event_id end as runner_up_event_id
    from ranked as top
    left join ranked as second on top.goal_id = second.goal_id and second.place = 2
    where top.place = 1
)

select *
from {{ ref('dim_goal') }} as goals
left join expected on goals.goal_id = expected.goal_id
left join {{ ref('fct_goal_moment') }} as moments on goals.goal_id = moments.goal_id
where moments.event_id is distinct from expected.event_id
    or moments.close_call is distinct from expected.close_call
    or moments.runner_up_event_id is distinct from expected.runner_up_event_id
