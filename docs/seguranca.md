# Relatório de segurança

**Alvo:** API do escore, versão 2.0.0 · **Data:** 31/12/2026 · **Método:** OWASP API Security Top 10 (2023) e WSTG 4.2, em instância local

## Escopo

A API recebe seis meses de cartão e devolve pontos, motivos e provisão. Ela não tem usuário, não grava dado e não acessa a rede. O painel é uma página estática com números já somados. Fora do escopo: a infraestrutura de quem hospedar a API.

## Resultado

Nenhuma falha aberta. São 22 conferências contra o servidor em execução em [`testes/pentest.sh`](../testes/pentest.sh) e mais 20 entradas hostis nos testes em Python. As duas rodam no CI, e a primeira contra o contêiner.

| Risco | Teste |
|---|---|
| API3, propriedades não previstas | campo extra no JSON é recusado com 422 |
| API4, consumo sem limite | corpo de 1 MB, com e sem tamanho anunciado; JSON com 100 mil níveis; 100 clientes por pedido; 60 pedidos por minuto |
| API7, requisição forjada pelo servidor | a API não faz requisição |
| API8, configuração | documentação fechada, cabeçalhos em toda resposta, sem CORS, servidor não identificado |
| Número que quebra a conta | infinito, texto, valor fora da escala e lista de tamanho errado são recusados com 422 |
| Desserialização insegura (CWE-502) | modelo em JSON, com SHA-256 e formato conferidos |
| Vazamento por erro ou log | a validação diz o campo e o problema, nunca o valor recebido; o log não leva conteúdo |
| Limite de pedidos falsificado (CWE-348) | trocar o `X-Forwarded-For` não dá cota nova: o servidor sobe com `proxy_headers` desligado |
| Caminho de arquivo | `../` e `%2e%2e` devolvem 404 |

API1, API2 e API5 tratam de autorização entre usuários e não se aplicam: não há conta nem dado guardado.

## Carga de dados

- O zip do Banco Central tem limite de tamanho, antes e depois de aberto, e só entram nomes no formato esperado.
- A soma da carteira é conferida antes de o arquivo substituir o anterior. Transferência cortada não apaga a versão boa.
- O arquivo da UCI só entra com o SHA-256 conhecido.

## Limites conhecidos

- O limite de pedidos vive na memória de um processo. Com mais de uma cópia da API, ele precisa ir para o proxy.
- A API não autentica. Para uso interno, ponha um proxy com autenticação na frente.
- O SHA-256 dentro do modelo pega arquivo corrompido ou editado por engano. Não é assinatura: quem altera o arquivo pode recalcular.

## Como repetir

```bash
anteparo servir &
bash testes/pentest.sh http://127.0.0.1:8000
```

O roteiro recusa qualquer endereço que não seja a própria máquina.
