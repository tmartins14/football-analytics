-- Values read from the Paris 2024 reports, already in the long shape.
-- value_text is null where the code could not read the number.
select
    match_id,
    team_id,
    metric_id,
    value as value_text,
    {{ to_number('value') }} as value,
    unit,
    source_page as source_page_text,
    try_cast(source_page as integer) as source_page
from {{ source('paris_2024', 'team_metrics') }}
