-- Canada's five World Cup matches equal canada_matches in control_values.json.
-- This proves the load matches the CSVs, not FIFA.
{{ config(tags = ['full_data']) }}

with control as (
    select unnest(canada_matches) as cells
    from read_json('{{ var("control_values_path") }}', columns = {
        canada_matches: 'MAP(VARCHAR, VARCHAR)[]'
    })
),

expected as (
    select match_id, entry.key as metric_id, entry.value::double as value
    from (select cells['match_id'] as match_id, unnest(map_entries(cells)) as entry from control)
    where entry.key != 'match_id'
)

select expected.*, facts.value as found
from expected
left join {{ ref('fct_team_match_metric') }} as facts
    on expected.match_id = facts.match_id
    and expected.metric_id = facts.metric_id
    and facts.team_id = 'CAN'
    and facts.source_id = 'wc26_csv'
where facts.value is distinct from expected.value

union all

select 'no control values found', null, null, null
where not exists (select * from expected)
