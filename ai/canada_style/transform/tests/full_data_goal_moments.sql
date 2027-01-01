-- The eight key moments, and the goal counts, equal control_values.json.
{{ config(tags = ['full_data']) }}

with control as (
    select key_moments, goals
    from read_json('{{ var("control_values_path") }}', columns = {
        key_moments: 'STRUCT(match_id VARCHAR, scorer VARCHAR, player VARCHAR, category VARCHAR, close_call BOOLEAN)[]',
        goals: 'STRUCT(
            men_2024 INTEGER,
            men_2022 INTEGER,
            women_2023 INTEGER,
            total INTEGER,
            from_throw_in_corner_or_free_kick INTEGER
        )'
    })
),

expected as (
    select unnest(key_moments, recursive := true) from control
),

found as (
    select goals.match_id, goals.scorer, moments.player_name as player, moments.category, moments.close_call
    from {{ ref('dim_goal') }} as goals
    inner join {{ ref('fct_goal_moment') }} as moments on goals.goal_id = moments.goal_id
),

counts as (
    select
        count(*) filter (where team_id = 'CAN' and competition like '% 2024') as men_2024,
        count(*) filter (where team_id = 'CAN' and competition like '% 2022') as men_2022,
        count(*) filter (where team_id = 'CAN-W' and competition like '% 2023') as women_2023,
        count(*) as total,
        count(*) filter (where start_type in ('throw_in', 'corner', 'free_kick')) as set_starts
    from {{ ref('dim_goal') }}
)

select 'missing' as problem, * from (select * from expected except all select * from found)

union all

select 'unexpected', * from (select * from found except all select * from expected)

union all

select 'goal counts', null, null, null, null, null
from control, counts
where goals.men_2024 != counts.men_2024
    or goals.men_2022 != counts.men_2022
    or goals.women_2023 != counts.women_2023
    or goals.total != counts.total
    or goals.from_throw_in_corner_or_free_kick != counts.set_starts
