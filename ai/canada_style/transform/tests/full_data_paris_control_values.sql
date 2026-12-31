-- Both teams' numbers in Canada's four Paris 2024 matches, and Canada's averages
-- over them, equal paris_2024 in control_values.json.
{{ config(tags = ['full_data']) }}

with control as (
    select paris_2024.canada_averages as averages, paris_2024.matches as matches
    from read_json('{{ var("control_values_path") }}', columns = {
        paris_2024: 'STRUCT(
            canada_averages MAP(VARCHAR, DOUBLE),
            matches MAP(VARCHAR, MAP(VARCHAR, STRUCT(
                goals DOUBLE,
                in_possession MAP(VARCHAR, DOUBLE),
                out_of_possession MAP(VARCHAR, DOUBLE),
                total_pressures DOUBLE,
                direct_pressures DOUBLE,
                forced_turnovers DOUBLE,
                shape MAP(VARCHAR, DOUBLE[])
            )))
        )'
    })
),

by_match as (
    select match.key as match_id, unnest(map_entries(match.value)) as team
    from (select unnest(map_entries(matches)) as match from control)
),

by_team as (
    select match_id, team.key as team_id, team.value as numbers from by_match
),

expected as (
    select
        match_id,
        team_id,
        unnest([
            'key.goals', 'key.forced_turnovers', 'pressure.total_pressures', 'pressure.direct_pressures'
        ]) as metric_id,
        unnest([
            numbers.goals, numbers.forced_turnovers, numbers.total_pressures, numbers.direct_pressures
        ]) as value
    from by_team

    union all

    select match_id, team_id, 'phase.in_possession.' || phase.key, phase.value
    from (select match_id, team_id, unnest(map_entries(numbers.in_possession)) as phase from by_team)

    union all

    select match_id, team_id, 'phase.out_of_possession.' || phase.key, phase.value
    from (select match_id, team_id, unnest(map_entries(numbers.out_of_possession)) as phase from by_team)

    union all

    select
        match_id,
        team_id,
        'shape.' || block.key || '.' || unnest(['width_m', 'length_m', 'line_height_m']),
        unnest(block.value)
    from (select match_id, team_id, unnest(map_entries(numbers.shape)) as block from by_team)
),

facts as (
    select * from {{ ref('fct_team_match_metric') }} where source_id = 'fifa_pdf_oft24'
),

expected_averages as (
    select
        case entry.key
            when 'goals' then 'key.goals'
            when 'attacking_transition' then 'phase.in_possession.attacking_transition'
            when 'counter_attack' then 'phase.in_possession.counter_attack'
            else 'phase.out_of_possession.' || entry.key
        end as metric_id,
        entry.value as value
    from (select unnest(map_entries(averages)) as entry from control)
),

averages as (
    select metric_id, avg(value) as value from facts where team_id = 'CAN-W' group by metric_id
)

select expected.*, facts.value as found
from expected
left join facts
    on expected.match_id = facts.match_id
    and expected.team_id = facts.team_id
    and expected.metric_id = facts.metric_id
where facts.value is distinct from expected.value

union all

select 'average', 'CAN-W', expected_averages.metric_id, expected_averages.value, averages.value
from expected_averages
left join averages on expected_averages.metric_id = averages.metric_id
where averages.value is distinct from expected_averages.value

union all

-- 4 matches x 2 teams x (4 single numbers + 17 phases + 9 shape numbers), and 6 averages.
select 'control values found', null, null, 246, (select count(*) from expected) + (select count(*) from expected_averages)
where (select count(*) from expected) + (select count(*) from expected_averages) != 246
