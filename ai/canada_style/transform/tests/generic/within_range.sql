{# Fails when a value is outside low to high. Nulls pass. #}
{% test within_range(model, column_name, low, high) %}
select *
from {{ model }}
where {{ column_name }} not between {{ low }} and {{ high }}
{% endtest %}
