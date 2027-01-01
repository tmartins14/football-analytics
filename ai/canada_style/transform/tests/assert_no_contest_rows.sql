-- CONTEST is possession nobody controlled, not a team.
select *
from {{ ref('fct_team_match_metric') }}
where team_id = 'CONTEST'
