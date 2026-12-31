-- One row per goal: the key moment and the off-ball picture around it.
select * from {{ ref('stg_goal_moments') }}
