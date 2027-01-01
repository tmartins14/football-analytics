-- Paris 2024 had 26 matches and 12 teams, so a metric that can be ranked has 52 rows
-- (stage 1b spec). A metric with an unreadable value is not ranked and is not counted.
{{ config(tags = ['full_data']) }}

with ranked as (
    select metric_id, match_id, team_id
    from {{ ref('fct_team_match_metric') }}
    where source_id = 'fifa_pdf_oft24'
        and metric_id not in (
            select metric_id
            from {{ ref('rejected_rows') }}
            where source_id = 'fifa_pdf_oft24' and metric_id is not null
        )
),

counts as (
    select
        metric_id as counted,
        count(distinct match_id) as matches,
        count(distinct team_id) as teams,
        count(*) as team_matches
    from ranked
    group by metric_id

    union all

    select
        'dimensions',
        (select count(*) from {{ ref('dim_match') }} where source_id = 'fifa_pdf_oft24'),
        (select count(*) from {{ ref('dim_team') }} where team_set = 'women'),
        52
)

select *
from counts
where matches != 26 or teams != 12 or team_matches != 52
