{# Cast text to a number. Text that is not a finite number becomes null, and
   stg_team_metrics then rejects the row as cast_failed. #}
{% macro to_number(column) -%}
case when isfinite(try_cast({{ column }} as double)) then try_cast({{ column }} as double) end
{%- endmacro %}
