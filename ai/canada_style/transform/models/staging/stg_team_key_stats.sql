-- Key statistics in the long shape. The CSV has no page number.
select
    match_id,
    team_id,
    'key.' || {{ metric_slug('metric') }} as metric_id,
    value as value_text,
    {{ to_number('value') }} as value,
    case
        when unit is not null then unit
        when metric = 'xG (Expected Goals)' then 'xG'
        else 'count'
    end as unit,
    cast(null as varchar) as source_page_text,
    cast(null as integer) as source_page
from {{ source('worldcup26', 'team_key_stats') }}
