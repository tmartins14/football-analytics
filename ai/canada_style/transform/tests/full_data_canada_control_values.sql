-- Canada's control values. They are listed in docs/specs/canada-01-facts-table.md,
-- not in control_values.json. They prove the load matches the CSVs, not FIFA.
{{ config(tags = ['full_data']) }}

with control (match_id, possession, high_press, total_pressures, corners) as (
    values
        ('2026-M003-CAN-BIH', 52.8, 6, 160, 9),
        ('2026-M027-CAN-QAT', 65.8, 8, 107, 19),
        ('2026-M051-SUI-CAN', 40.1, 10, 299, 7),
        ('2026-M073-RSA-CAN', 35.6, 7, 344, 4),
        ('2026-M090-CAN-MAR', 37.5, 6, 273, 11)
),

expected as (
    select match_id, 'key.possession' as metric_id, possession::double as value from control
    union all
    select match_id, 'phase.out_of_possession.high_press', high_press from control
    union all
    select match_id, 'pressure.total_pressures', total_pressures from control
    union all
    select match_id, 'set_play.summary.total_corners', corners from control
)

select expected.*, facts.value as found
from expected
left join {{ ref('fct_team_match_metric') }} as facts
    on expected.match_id = facts.match_id
    and expected.metric_id = facts.metric_id
    and facts.team_id = 'CAN'
    and facts.source_id = 'wc26_csv'
where facts.value is distinct from expected.value
