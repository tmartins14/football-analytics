-- Phase shares in the long shape. They do not add up to 100 and are not rescaled.
-- The CSV has no page number.
select
    match_id,
    team_id,
    'phase.' || {{ metric_slug('phase_group') }} || '.' || {{ metric_slug('phase') }} as metric_id,
    value as value_text,
    {{ to_number('value') }} as value,
    unit,
    cast(null as varchar) as source_page_text,
    cast(null as integer) as source_page
from {{ source('worldcup26', 'team_phases') }}
