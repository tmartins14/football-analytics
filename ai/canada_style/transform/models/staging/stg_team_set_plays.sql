-- Set plays in the long shape. The left and right side splits are not loaded.
select
    match_id,
    team_id,
    'set_play.' || {{ metric_slug('category') }} || '.' || {{ metric_slug('metric') }} as metric_id,
    value as value_text,
    {{ to_number('value') }} as value,
    'count' as unit,
    source_page as source_page_text,
    try_cast(source_page as integer) as source_page
from {{ source('worldcup26', 'team_set_plays') }}
