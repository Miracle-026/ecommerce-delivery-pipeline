{# Fails if the later event is recorded before the earlier one. Empty times are ignored. #}
{% test in_time_order(model, earlier, later) %}
select *
from {{ model }}
where {{ later }} < {{ earlier }}
{% endtest %}
