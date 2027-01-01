-- Defensive pressure, turned from one column per metric into the long shape.
{% set metrics = [
    'total_pressures',
    'direct_pressures',
    'avg_pressure_duration_s',
    'forced_turnovers',
    'ball_recovery_time_s',
    'pushing_on_into_pressing',
    'pushing_on',
    'pressing_direction_inside',
    'pressing_direction_outside',
] %}

{% for metric in metrics %}
select
    match_id,
    team_id,
    'pressure.{{ metric }}' as metric_id,
    {{ metric }} as value_text,
    {{ to_number(metric) }} as value,
    '{{ "s" if metric.endswith("_s") else "count" }}' as unit,
    source_page as source_page_text,
    try_cast(source_page as integer) as source_page
from {{ source('worldcup26', 'team_defensive_pressure') }}
{% if not loop.last %}union all{% endif %}
{% endfor %}
