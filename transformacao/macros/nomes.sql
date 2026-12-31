{# Usa o nome do esquema como está escrito, sem o prefixo que o dbt põe. #}
{% macro generate_schema_name(custom_schema_name, node) %}
    {{ custom_schema_name or target.schema }}
{% endmacro %}

{# Parte da carteira, com nulo quando não há carteira. Zero seria mentira. #}
{% macro taxa(parte, todo) %}
    round({{ parte }} / nullif({{ todo }}, 0), 6)
{% endmacro %}
