-- One row per metric, from the metric_definitions seed.
select
    metric_id,
    label,
    definition,
    unit,
    principle,
    higher_means,
    definition_status
from {{ ref('metric_definitions') }}
