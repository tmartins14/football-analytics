-- Values with a percentage unit fall between 0 and 100.
select *
from {{ ref('fct_team_match_metric') }}
where unit = '%' and not (value between 0 and 100)
