-- One row per on-ball action in the 20 seconds before a goal. The goal is the last one.
select * from {{ ref('stg_goal_actions') }}
