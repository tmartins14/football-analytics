-- Goals in the facts table equal the published score, which leaves out shoot-outs.
with scores as (
    select source_id, match_id, home_team_id as team_id, home_score as score from {{ ref('dim_match') }}
    union all
    select source_id, match_id, away_team_id, away_score from {{ ref('dim_match') }}
)

select facts.source_id, facts.match_id, facts.team_id, facts.value as goals, scores.score
from {{ ref('fct_team_match_metric') }} as facts
left join scores
    on facts.source_id = scores.source_id
    and facts.match_id = scores.match_id
    and facts.team_id = scores.team_id
where facts.metric_id = 'key.goals' and facts.value is distinct from scores.score
