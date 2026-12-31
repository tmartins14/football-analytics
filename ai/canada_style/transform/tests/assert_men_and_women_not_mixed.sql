-- Women's team IDs end in -W, men's don't, and each source holds only one set.
select teams.team_id, teams.team_set, facts.source_id
from {{ ref('dim_team') }} as teams
left join (select distinct team_id, source_id from {{ ref('fct_team_match_metric') }}) as facts
    on teams.team_id = facts.team_id
where (teams.team_set = 'women') != (teams.team_id like '%-W')
    or (teams.team_set = 'women') != (facts.source_id = 'fifa_pdf_oft24')
