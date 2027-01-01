-- One row per Canada goal with open event data.
select * from {{ ref('stg_goals') }}
