{# Valor fora da faixa esperada. Nulo não conta: há quem não tenha carteira. #}
{% test entre(model, column_name, minimo=0, maximo=1) %}
    select {{ column_name }} as valor
    from {{ model }}
    where {{ column_name }} < {{ minimo }} or {{ column_name }} > {{ maximo }}
{% endtest %}
