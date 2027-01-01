-- Row counts by family, and rejected CONTEST rows, match control_values.json.
{{ config(tags = ['full_data']) }}

with control as (
    select
        unnest(['key', 'phase', 'pressure', 'set_play', 'total', 'contest']) as counted,
        unnest([rows.key, rows.phase, rows.pressure, rows.set_play, rows.total, contest_rows_rejected]) as expected
    from read_json('{{ var("control_values_path") }}', columns = {
        rows: 'STRUCT("key" BIGINT, phase BIGINT, pressure BIGINT, set_play BIGINT, total BIGINT)',
        contest_rows_rejected: 'BIGINT'
    })
),

facts as (
    select split_part(metric_id, '.', 1) as family
    from {{ ref('fct_team_match_metric') }}
    where source_id = 'wc26_csv'
),

actual as (
    select family as counted, count(*) as found from facts group by family
    union all
    select 'total', count(*) from facts
    union all
    select 'contest', count(*) from {{ ref('rejected_rows') }} where reason = 'possession_in_contest'
)

select counted, expected, found
from control
full join actual using (counted)
where expected is distinct from found
