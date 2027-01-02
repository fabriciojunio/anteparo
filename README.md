# Anteparo

*[Read this in English](README.en.md)*

O crédito do Brasil, mês a mês desde 2012, e um motor que calcula quanto separar para o que não vai ser pago.

**[Abrir o painel](https://fabriciojunio.github.io/anteparo/)** · carteira do Banco Central até outubro de 2026

![Painel do Anteparo](docs/imagens/painel.png)

## O que os dados mostram

- **De cada R$ 100 emprestados às famílias, R$ 6,34 estão em atraso acima de 90 dias.** Os 6,34% são o ponto mais alto desde o começo da série, em julho de 2012.
- **O crédito rural explica 36% da alta em dois anos,** com só 14% da carteira das famílias.
- **Quem ganha mais de 20 salários deixou de ser exceção:** de 2,0% para 6,2%. Sem o crédito rural, a alta seria até 4,6%.
- **Comparar estados pela taxa bruta engana.** Com a mesma mistura de produtos para todos, o Amapá sai do 14º para o 1º lugar, e Rondônia vai do 9º para o 21º.
- **A alta acompanha os juros, não o desemprego.** A mudança da Selic andou uns seis meses à frente da mudança do atraso. É associação, não prova de causa.

## Como funciona

```mermaid
flowchart LR
  A[SCR.data e séries<br>do Banco Central] -->|ETag e SHA-256| B[(bruta)]
  B -->|dbt| C[(prata)] --> D[(ouro<br>modelo estrela)] --> E[(marts)]
  B -->|Spark| L[(Delta Lake)] -.->|mesmo número| E
  E --> P[Painel]
  F[Contratos da UCI] --> G[Escore em pontos] --> H[Âncora de 12 meses]
  I[Matriz de migração] --> H --> J[Provisão por estágio]
  E -->|cenários| J
  J --> P
  G --> K[API]
```

| Parte | O que tem | Onde |
|---|---|---|
| Carga | 172 meses e 28,3 milhões de linhas, com soma conferida mês a mês | [`anteparo/adaptadores/banco_central.py`](anteparo/adaptadores/banco_central.py) |
| Transformação | modelo estrela com dbt e DuckDB, e 40 testes de dados | [`transformacao/`](transformacao) |
| Segundo motor | a mesma transformação em PySpark e Delta Lake, comparada com a do dbt | [`lago/`](lago) |
| Orquestração | a carga do mês em uma DAG do Airflow, executada inteira no CI | [`orquestracao/`](orquestracao) |
| Análises em SQL | seis perguntas, com decomposição, padronização e defasagem | [`analises/`](analises) |
| Risco | escore em pontos, migração, estágios, cenários e perda esperada, em NumPy | [`anteparo/dominio/`](anteparo/dominio) |
| API | pontos, motivos e provisão por cliente, em contêiner sem privilégio | [`anteparo/interface/api.py`](anteparo/interface/api.py) |
| Painel | 13 gráficos com tabela, teclado, celular e tema escuro | [`painel/`](painel) |

## O escore e a provisão

O Banco Central publica a carteira somada, sem contrato. O escore usa então uma base pública com o desfecho de cada cliente: 29.965 cartões de Taiwan, de 2005. Ela prova o método. O nível de risco dela não vale para o Brasil.

| Modelo | Gini em 7.492 clientes nunca vistos | KS |
|---|---|---|
| Regra: só o atraso de hoje | 0,413 | 0,386 |
| **Escore em pontos** | **0,553** | **0,422** |
| Árvores de decisão | 0,586 | 0,447 |

- **As árvores ganham por 0,033** (intervalo de 0,021 a 0,045). O escore fica porque a tabela inteira cabe em uma página e a explicação é a própria soma.
- **Recusar os 20% piores evita 51,3% dos maus pagadores e custa 11,2% dos bons.** A inadimplência de quem entra cai de 22,1% para 13,5%.
- **Sexo, idade, escolaridade e estado civil ficam fora.** Somados às árvores, dariam 0,001 de Gini, com intervalo que inclui zero.
- **A chance do escore não entra na provisão.** Ela responde pelo mês seguinte, e a norma pede 12 meses. A chance em um ano sai da migração entre faixas de atraso: 6,9% para quem está em dia e 21,0% para quem já atrasa. Trocar uma pela outra multiplica a provisão por 1,9.
- **Provisão de 6,1% do que está emprestado:** 3,4% no estágio 1, 15,3% no estágio 2 e 65% no estágio 3, no formato da IFRS 9 e da Resolução CMN 4.966.
- **O que mais pesa não está na base.** Mudar a perda depois da cobrança de 65% para 85% aumenta a provisão em 31%.

Para o país, a previsão de seis meses erra 0,33 ponto em média, contra 0,47 de repetir o último valor. O intervalo do ganho vai de zero a 57%, então ele pode ser quase nulo.

Limites, erros e uso indicado estão na [ficha do modelo](docs/ficha-do-modelo.md).

## Dois motores, o mesmo número

A transformação existe em dbt com DuckDB e em PySpark com Delta Lake. Na base inteira, os dois chegam aos mesmos valores nas 15.618 linhas que alimentam o painel.

| 28,3 milhões de linhas, na mesma máquina | Tempo |
|---|---|
| **dbt com DuckDB** | **24 s** |
| Spark com Delta, base inteira | 181,6 s |
| Spark com Delta, só o mês revisado | 56,6 s |

Neste tamanho, o Spark perde, e por isso o DuckDB é o caminho principal. O Spark está pronto para quando a base não couber em uma máquina. A conta completa está na [decisão 8](docs/adr/0008-segundo-motor-em-spark-e-delta.md).

## Como rodar

Precisa de Python 3.11 ou mais novo e de 2 GB livres.

```bash
pip install --require-hashes -r requisitos/dev.txt && pip install --no-deps -e .
anteparo carregar        # baixa a carteira, as séries e os contratos
anteparo transformar     # monta a base e roda os testes de dados
anteparo treinar         # compara os modelos e guarda o escolhido
anteparo provisionar     # provisão por estágio
```

Para ver sem baixar nada, use a amostra do repositório: `anteparo transformar --bronze testes/dados/bronze --estados 1`.

O caminho do Spark precisa de Java 17 ou mais novo e de Linux ou macOS para gravar: `pip install --require-hashes -r requisitos/lago.txt`, `python -m lago montar` e `python -m lago conferir`.

O modelo treinado já vem junto. A API sobe com `anteparo servir` ou `docker compose up`:

```bash
curl -s localhost:8000/v1/pontuar -H 'content-type: application/json' -d '{"clientes": [{
  "limite": 200000, "atrasos": [0, 0, 0, 0, 2, 2],
  "faturas": [90000, 95000, 99000, 120000, 130000, 140000],
  "pagamentos": [5000, 5000, 5000, 5000, 0, 0]}]}'
```

## Testes

```bash
pytest testes --cov          # 232 testes, 99% de cobertura
pytest testes_lago           # mais 35, do Spark e do Delta (pede Java e Linux)
(cd painel && node --test)   # gráficos e a conta do escore no navegador
bash testes/pentest.sh http://127.0.0.1:8000
```

Um dos testes monta a base com uma amostra real e segue até a resposta da API. Outro confere se os números deste arquivo são os do relatório gerado.

## Documentação

- [Dicionário de dados](docs/dicionario-de-dados.md), com os campos que costumam ser lidos errado
- [Decisões](docs/adr), com o custo de cada uma
- [Ficha do modelo](docs/ficha-do-modelo.md) e [relatório de segurança](docs/seguranca.md)
- [Design do painel](DESIGN.md) e [histórico de versões](CHANGELOG.md)

## Limitações

- Os contratos são de outro país e de 2005. Nenhum número do escore ou da provisão descreve o Brasil.
- A base não diz quanto se recupera na cobrança. A perda de 65% é uma suposição, e por isso a sensibilidade é publicada.
- A carteira só conta quem deve mais de R$ 200 a uma instituição, e a regra mudou em 2016.
- O painel é atualizado à mão. A carga mensal só confere se a origem mudou.
- É projeto de estudo e não serve para decidir crédito de ninguém.

## Autor

Fabrício Júnio · [GitHub](https://github.com/fabriciojunio) · [LinkedIn](https://www.linkedin.com/in/fabricio-junio-dias)

Código sob licença [MIT](LICENSE). Os dados têm licença própria: veja [DADOS.md](DADOS.md).
