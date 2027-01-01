-- The facts table: one row per match, team, metric and source.
select
    match_id,
    team_id,
    metric_id,
    source_id,
    value,
    unit,
    source_page,
    'measured' as status
from {{ ref('stg_team_metrics') }}
where reject_reason is null
