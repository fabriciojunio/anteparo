-- Um grupo de clientes por mês, com tipo certo e nome limpo. A origem mudou o
-- nome de algumas modalidades ao longo do tempo; aqui o espaço dobrado e o
-- "(ex-...)" saem, e a comparação entre anos volta a funcionar.
select
    last_day(try_cast(data_base as date)) as mes,
    uf,
    segmento,
    cliente,
    trim(cnae_ocupacao) as ocupacao,
    trim(porte) as porte,
    trim(regexp_replace(regexp_replace(modalidade, '\(ex-.*\)', ''), '\s+', ' ', 'g')) as modalidade,
    trim(regexp_replace(submodalidade, '\s+', ' ', 'g')) as submodalidade,
    carteira_ativa,
    vencido_de_15_ate_90_dias as parcelas_vencidas_15_a_90,
    carteira_inadimplencia as carteira_inadimplente,
    ativo_problematico,
    operacoes_abertas,
    grupos_sob_sigilo
from read_parquet('{{ var("bronze") }}/scrdata_*.parquet')
