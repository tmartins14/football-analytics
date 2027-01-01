-- The unit on each fact is the unit the metric is defined with.
select facts.metric_id, facts.unit, metrics.unit as defined_unit
from {{ ref('fct_team_match_metric') }} as facts
inner join {{ ref('dim_metric') }} as metrics on facts.metric_id = metrics.metric_id
where facts.unit is distinct from metrics.unit
