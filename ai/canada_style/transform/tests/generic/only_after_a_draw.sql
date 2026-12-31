{# Fails when a shoot-out result is given for a match that was not level. #}
{% test only_after_a_draw(model, column_name) %}
select *
from {{ model }}
where {{ column_name }} is not null and home_score != away_score
{% endtest %}
