{# Haversine: the shortest distance over a sphere, in km. 6371 is the Earth's radius.
   Empty if any coordinate is empty. #}
{% macro distance_km(lat1, lng1, lat2, lng2) -%}
    2 * 6371 * asin(sqrt(
        sin(radians({{ lat2 }} - {{ lat1 }}) / 2) ^ 2
        + cos(radians({{ lat1 }})) * cos(radians({{ lat2 }}))
        * sin(radians({{ lng2 }} - {{ lng1 }}) / 2) ^ 2
    ))
{%- endmacro %}
