-- "Sem família" acima de 3% da carteira do mês quer dizer que a origem criou nomes
-- que a tabela de referência ainda não conhece.
select mes, cliente, parte
from {{ ref('mart_produto_mes') }}
where produto = 'Sem família' and parte > 0.03
