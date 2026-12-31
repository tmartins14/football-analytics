-- The third shape number, line height, falls from high to mid to low block for
-- every team in every match. If it doesn't, the numbers were read in the wrong order.
with heights as (
    select
        match_id,
        team_id,
        max(value) filter (where metric_id = 'shape.high.line_height_m') as high,
        max(value) filter (where metric_id = 'shape.mid.line_height_m') as mid,
        max(value) filter (where metric_id = 'shape.low.line_height_m') as low
    from {{ ref('fct_team_match_metric') }}
    where metric_id like 'shape.%.line_height_m'
    group by match_id, team_id
)

select *
from heights
where high <= mid or mid <= low or high <= low
