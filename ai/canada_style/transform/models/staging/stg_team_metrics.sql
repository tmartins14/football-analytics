-- Every stat row from every source, each with a reject_reason or null.
-- Rows without a reason go to fct_team_match_metric; the rest go to rejected_rows.
-- A new source adds its own staging model and one more entry here.
{% set stat_models = [
    ('team_key_stats', 'wc26_csv'),
    ('team_phases', 'wc26_csv'),
    ('team_defensive_pressure', 'wc26_csv'),
    ('team_set_plays', 'wc26_csv'),
    ('paris_team_metrics', 'fifa_pdf_oft24'),
] %}

with unioned as (
    {% for table_name, source_id in stat_models %}
    select
        *,
        '{{ source_id }}' as source_id,
        '{{ table_name }}' as source_table
    from {{ ref('stg_' ~ table_name) }}
    {% if not loop.last %}union all{% endif %}
    {% endfor %}
)

select
    *,
    case
        when team_id = 'CONTEST' then 'possession_in_contest'
        when regexp_full_match(value_text, '\d+ \(\d+\)') then 'two_numbers_in_one_cell'
        when source_id = 'fifa_pdf_oft24' and value_text is null then 'unreadable_in_pdf'
        when value is null then 'cast_failed'
        when source_page_text is not null and source_page is null then 'cast_failed'
    end as reject_reason
from unioned
