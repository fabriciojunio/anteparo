# Histórico de versões

O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e a numeração segue o [versionamento semântico](https://semver.org/lang/pt-BR/).

## [2.2.0] - 2027-01-01

### Adicionado
- Efeito do ponto de corte nos clientes lacrados: quantos maus pagadores se evita e quantos bons se recusa em 10%, 20% e 30%.

## [2.1.0] - 2027-01-01

### Adicionado
- A transformação também em PySpark com Delta Lake, com contrato de entrada, oito conferências e troca só dos meses revisados.
- Comparação entre o Spark e o dbt na base inteira: nenhuma diferença em 15.618 linhas.
- Carga do mês em uma DAG do Airflow, executada no CI com a amostra real.

### Corrigido
- A carga parava no começo do ano, antes de o Banco Central publicar o arquivo novo. Ano passado que falta continua sendo erro.

## [2.0.0] - 2026-12-31

### Adicionado
- Carteira de crédito do Brasil, de 07/2012 a 10/2026, com 28,3 milhões de linhas em modelo estrela e 40 testes de dados.
- Seis análises em SQL e painel com 13 gráficos.
- Escore em pontos, matriz de migração, cenários tirados da história e previsão de seis meses.
- API com pontos, motivos e provisão, em contêiner sem privilégio, com teste de invasão próprio.
- Esteira com testes, análise estática e varredura de segredos, dependências e contêiner.

### Alterado
- O pacote passou de `credito` para `anteparo`.
- A escolha é o escore em pontos, e a perda para as árvores é publicada com intervalo.

### Corrigido
- **A versão 1 usava a chance de atrasar no mês seguinte como se fosse a de 12 meses.** Nesta base, isso multiplica a provisão por 1,9. Os números de provisão da versão 1 não devem ser usados.
- O desconto a valor presente era feito uma vez, no meio do prazo. Agora é mês a mês.
- Gini e KS tratam empate do jeito certo.
- 35 linhas duplicadas da base da UCI saíram do treino e do teste.

## [1.0.0] - 2026-10

### Adicionado
- Provisão por estágio sobre a base de cartões da UCI, com comparação de três modelos.
