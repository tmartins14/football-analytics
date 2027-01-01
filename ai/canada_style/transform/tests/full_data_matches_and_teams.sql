-- The World Cup's match and team counts equal control_values.json.
{{ config(tags = ['full_data']) }}

with control as (
    select matches, teams
    from read_json('{{ var("control_values_path") }}', columns = {matches: 'BIGINT', teams: 'BIGINT'})
),

counts as (
    select 'facts' as counted, count(distinct match_id) as matches, count(distinct team_id) as teams
    from {{ ref('fct_team_match_metric') }}
    where source_id = 'wc26_csv'

    union all

    select
        'dimensions',
        (select count(*) from {{ ref('dim_match') }} where source_id = 'wc26_csv'),
        (select count(*) from {{ ref('dim_team') }} where team_set = 'men')
)

select counts.*, control.matches as expected_matches, control.teams as expected_teams
from counts
cross join control
where counts.matches is distinct from control.matches or counts.teams is distinct from control.teams
