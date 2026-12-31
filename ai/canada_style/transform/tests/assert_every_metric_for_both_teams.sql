-- Within each source, every metric appears for both teams in every match.
-- A Paris 2024 value may be missing only if rejected_rows says it was unreadable.
-- The World Cup rows get no such allowance.
with match_teams as (
    select source_id, match_id, home_team_id as team_id from {{ ref('dim_match') }}
    union all
    select source_id, match_id, away_team_id as team_id from {{ ref('dim_match') }}
),

source_metrics as (
    select distinct source_id, metric_id from {{ ref('fct_team_match_metric') }}
),

expected as (
    select match_teams.source_id, match_id, team_id, metric_id
    from match_teams
    inner join source_metrics on match_teams.source_id = source_metrics.source_id
),

actual as (
    select source_id, match_id, team_id, metric_id from {{ ref('fct_team_match_metric') }}
),

recorded_gaps as (
    select source_id, match_id, team_id, metric_id
    from {{ ref('rejected_rows') }}
    where source_id = 'fifa_pdf_oft24' and reason = 'unreadable_in_pdf'
)

(select 'missing' as problem, * from (
    select * from expected except select * from actual except select * from recorded_gaps
))
union all
(select 'unexpected' as problem, * from (select * from actual except select * from expected))
