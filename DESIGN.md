# Design do painel

> Valores visuais só em [`painel/tokens.css`](painel/tokens.css). Aqui ficam o motivo e as regras.

## 1. Visão geral

- **Produto:** painel da inadimplência do país e de quanto separar para ela.
- **Quem usa:** analista de crédito, jornalista e estudante. Quem não é da área precisa entender o topo da página.
- **Tarefa principal:** achar um número e saber de onde ele veio.
- **É:** calmo, exato, técnico sem jargão. **Não é:** alarmista, aplicativo de banco, vendedor.
- **Princípios:** o título diz a conclusão; todo gráfico tem a tabela; o limite do dado aparece junto do dado.

## 2. De onde vem o visual

- **Referência:** a régua de margem de rio, a placa amarela que mede enchente e guarda a marca das cheias antigas. Inadimplência funciona igual: importa o nível de hoje e o de antes.
- **Assinatura:** a régua no topo, com a água no nível do mês e as marcas de outras datas. À esquerda, o anteparo que segura a água.
- **Ficou de fora:** cifrão, cofre, seta de bolsa, vermelho de perigo e degradê de aplicativo financeiro.

## 3. Cores

| Token | De onde vem | Para que serve | Nunca usar para |
|---|---|---|---|
| `--board` | margem à noite | topo e balão de leitura | fundo de gráfico |
| `--board-rule` | placa da régua | o número principal e a placa | texto sobre fundo claro |
| `--board-water` | água | só dentro da régua | série de gráfico |
| `--series-1` a `--series-4` | contraste entre si | séries, nessa ordem | dizer que algo é bom ou ruim |
| `--quiet` | cinza do fundo | contexto | série que precisa ser lida |

- Contraste conferido no CI por [`painel/contraste.json`](painel/contraste.json), nos dois temas.
- A ordem das séries foi testada para daltonismo: vizinhas sempre se distinguem.

## 4. Tipografia

Fontes do sistema, sem download: a página abre rápido e não avisa terceiros sobre o visitante. Título e placa usam uma grotesca de sinalização. Tabela e eixo usam algarismos de largura igual.

## 5. Layout

- O título da seção fica ao lado dos gráficos no computador e acima deles até 960px.
- Filtro sempre acima do que ele altera.
- Nome que não cabe ao lado da barra sobe para cima dela. Nunca é cortado.
- Conferido em 390, 768 e 1440px, nos temas claro e escuro.

## 6. Gráficos

- Linha para tempo, barra para comparar, halteres para dois momentos do mesmo grupo. Nunca dois eixos verticais.
- Eixo começa no zero.
- Leitura por mouse, toque e teclado. Nas linhas, as setas percorrem os meses.

## 7. Voz

| Situação | Assim | Assim não |
|---|---|---|
| Título | O desemprego caiu e o atraso subiu | Análise de correlação macroeconômica |
| Termo técnico | Provisão é o dinheiro que a instituição separa para a perda que ainda vai aparecer | ECL lifetime |
| Limite | A base pública não diz quanto se recupera na cobrança | LGD não observável |
| Falha | Os dados não carregaram. Recarregue a página | Ocorreu um erro |
