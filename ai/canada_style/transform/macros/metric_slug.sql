{# Turn a source label such as "Counter-press" into an ID part: counter_press. #}
{% macro metric_slug(column) -%}
trim(regexp_replace(lower({{ column }}), '[^a-z0-9]+', '_', 'g'), '_')
{%- endmacro %}
