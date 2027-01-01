-- The tournament had 104 matches and 48 teams (stage 1 spec).
{{ config(tags = ['full_data']) }}

with counts as (
    select count(distinct match_id) as matches, count(distinct team_id) as teams
    from {{ ref('fct_team_match_metric') }}
    where source_id = 'wc26_csv'
),

dimensions as (
    select
        (select count(*) from {{ ref('dim_match') }} where source_id = 'wc26_csv') as matches,
        (select count(*) from {{ ref('dim_team') }} where team_set = 'men') as teams
)

select * from counts where matches != 104 or teams != 48
union all
select * from dimensions where matches != 104 or teams != 48
