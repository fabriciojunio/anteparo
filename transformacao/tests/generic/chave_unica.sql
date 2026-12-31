{# Combinação de colunas que não pode se repetir. #}
{% test chave_unica(model, colunas) %}
    select {{ colunas | join(', ') }}, count(*) as vezes
    from {{ model }}
    group by all
    having count(*) > 1
{% endtest %}
