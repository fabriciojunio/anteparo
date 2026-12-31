-- A inadimplência calculada aqui e a divulgada pelo Banco Central vêm de
-- documentos diferentes e não batem na casa decimal. Um ponto e meio de distância
-- já seria erro de carga.
select mes, inadimplencia_total, inadimplencia_total_scr
from {{ ref('mart_economia_mes') }}
where abs(inadimplencia_total - inadimplencia_total_scr) > 1.5
