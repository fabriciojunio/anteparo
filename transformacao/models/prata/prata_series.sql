-- Séries do SGS em formato longo: um valor por série e mês.
select
    codigo::integer as codigo,
    nome,
    last_day(mes::date) as mes,
    valor::double as valor
from read_csv('{{ var("bronze") }}/series.csv', header = true, all_varchar = true)
where valor is not null
