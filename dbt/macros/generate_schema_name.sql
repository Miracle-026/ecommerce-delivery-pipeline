{# By default dbt joins two names, giving "staging_marts". We want just "marts". #}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ custom_schema_name or target.schema }}
{%- endmacro %}
