"""O projeto inteiro em sete comandos.

anteparo carregar      baixa a carteira do Banco Central, as séries e os contratos
anteparo transformar   monta a base e roda os testes de dados
anteparo treinar       compara os modelos, mede tudo e guarda o escolhido
anteparo provisionar   calcula a provisão da carteira por estágio
anteparo monitorar     confere se um arquivo de clientes ainda parece com o treino
anteparo painel        gera os números do painel
anteparo servir        sobe a API
"""

from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

from ..adaptadores.banco_central import CargaRecusada
from ..adaptadores.base import Base, BaseAusente
from ..adaptadores.contratos import ContratosInvalidos
from ..adaptadores.modelo_em_disco import ModeloInvalido
from ..adaptadores.series import SerieInvalida

BRONZE = Path("dados/bronze")
ARQUIVO_DA_BASE = Path("dados/anteparo.duckdb")
MODELO = Path("modelo/anteparo.json")
RELATORIO = Path("resultados/relatorio.json")


def carregar(args) -> int:
    from ..adaptadores import banco_central, contratos, series

    bronze = banco_central.Bronze(args.bronze)
    for ano in args.anos:
        try:
            recibo, baixou = bronze.baixar(ano)
        except banco_central.AnoNaoPublicado:
            # A origem publica com uns dois meses de atraso, então em janeiro o ano
            # corrente ainda não existe lá. Isso não é defeito. Ano passado faltar é.
            if ano < date.today().year:
                raise
            print(f"{ano}: ainda não publicado")
            continue
        print(f"{ano}: {len(recibo.meses)} meses, {'baixado' if baixou else 'sem mudança'}")
    series.baixar(args.bronze)
    contratos.baixar(args.bronze)
    return 0


def transformar(args) -> int:
    projeto = Path(__file__).resolve().parents[2] / "transformacao"
    args.base.parent.mkdir(parents=True, exist_ok=True)
    # Processo separado: dentro deste, o dbt deixaria a base aberta para escrita e
    # nenhuma leitura seguinte conseguiria abrir o arquivo.
    return subprocess.run(
        [
            *(sys.executable, "-c", "from dbt.cli.main import cli; cli()", "build"),
            *("--project-dir", str(projeto), "--profiles-dir", str(projeto)),
            "--vars",
            json.dumps({"bronze": args.bronze.resolve().as_posix(), "estados": args.estados}),
        ],
        env={**os.environ, "ANTEPARO_BASE": str(args.base.resolve())},
        check=False,
    ).returncode


def treinar(args) -> int:
    from .. import __version__
    from ..adaptadores.contratos import baixar, ler
    from ..adaptadores.modelo_em_disco import salvar
    from ..aplicacao.ajuste import montar_modelo
    from ..aplicacao.relatorio import montar
    from ..aplicacao.treino import treinar as ajustar

    contratos = ler(baixar(args.bronze))
    r = ajustar(contratos.variaveis, contratos.desfecho, contratos.variaveis_com_sensiveis)
    modelo = montar_modelo(contratos, r.escore)
    relatorio = montar(contratos, r, modelo, Base(args.base).economia(), args.rodadas)
    medida = relatorio["comparacao"]["candidatos"]["escore"]
    ficha = {
        "versao": __version__,
        "treinado_em": date.today().isoformat(),
        "clientes_no_treino": len(r.treino),
        "gini": medida["gini"],
        "ks": medida["ks"],
        "brier": medida["brier"],
        "uso": "estudo de método; não decide crédito de ninguém",
    }
    salvar(montar_modelo(contratos, r.escore, ficha), args.modelo)
    args.relatorio.parent.mkdir(parents=True, exist_ok=True)
    args.relatorio.write_text(
        json.dumps(relatorio, ensure_ascii=False, indent=1, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(f"Gini {medida['gini']:.3f} em {len(r.lacrado)} clientes que o modelo nunca viu")
    print(f"modelo em {args.modelo}, números em {args.relatorio}")
    return 0


def provisionar(args) -> int:
    from ..adaptadores.contratos import baixar, ler
    from ..adaptadores.modelo_em_disco import carregar as abrir
    from ..aplicacao.provisao import Carteira

    m = abrir(args.modelo)
    c = Carteira.montar(ler(baixar(args.bronze)), m.escore, m.ancora, m.curva, m.consumo)
    print(f"{'':<12}{'contratos':>10}{'exposição':>16}{'provisão':>15}{'cobertura':>11}")
    for r in c.provisionar(m.hipoteses, m.criterio).resumo():
        print(
            f"{r['estagio']:<12}{r['contratos']:>10}{r['exposicao']:>16,.0f}"
            f"{r['provisao']:>15,.0f}{r['cobertura']:>10.1%}"
        )
    return 0


def monitorar(args) -> int:
    """Sai com código 2 quando a população mudou, para a rotina agendada avisar."""
    import pandas as pd

    from ..adaptadores.contratos import colunas, montar_variaveis
    from ..adaptadores.modelo_em_disco import carregar as abrir
    from ..aplicacao.ajuste import monitorar as comparar

    modelo = abrir(args.modelo)
    try:
        x = colunas(montar_variaveis(pd.read_csv(args.clientes)))
    except (KeyError, OSError, pd.errors.ParserError) as exc:
        raise ValueError(f"não foi possível ler {args.clientes}: {exc}") from exc
    linhas = comparar(modelo, x)
    print(json.dumps(linhas, ensure_ascii=False, indent=1))
    return 2 if any(linha["leitura"] == "mudou" for linha in linhas) else 0


def painel(args) -> int:
    from ..aplicacao.painel import gravar, montar

    if not args.relatorio.exists():
        raise ValueError(f"{args.relatorio} não existe. Rode: anteparo treinar")
    relatorio = json.loads(args.relatorio.read_text(encoding="utf-8"))
    destino = gravar(montar(Base(args.base), relatorio), args.saida)
    print(f"{destino}: {destino.stat().st_size / 1024:.0f} KB")
    return 0


def servir(args) -> int:
    import uvicorn

    os.environ.setdefault("ANTEPARO_MODELO", str(args.modelo))
    uvicorn.run(
        "anteparo.interface.api:app_do_ambiente",
        factory=True,
        host=args.endereco,
        port=args.porta,
        server_header=False,
        access_log=False,
        # Ligado, que é o padrão, o servidor troca o endereço do cliente pelo que
        # vier no X-Forwarded-For, e o limite de pedidos deixa de valer.
        proxy_headers=False,
    )
    return 0


def _anos(texto: str) -> range:
    """Aceita "2024" ou "2012-2026"."""
    partes = texto.split("-")
    try:
        de, ate = int(partes[0]), int(partes[-1])
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"período inválido: {texto!r}") from exc
    if len(partes) > 2 or de > ate:
        raise argparse.ArgumentTypeError(f"período inválido: {texto!r}")
    return range(de, ate + 1)


def _argumentos() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="anteparo", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    comandos = ap.add_subparsers(dest="comando", required=True)

    def novo(funcao, *opcoes):
        p = comandos.add_parser(funcao.__name__)
        p.set_defaults(funcao=funcao)
        for nome, extras in opcoes:
            p.add_argument(nome, **extras)

    base = ("--base", {"type": Path, "default": ARQUIVO_DA_BASE})
    bronze = ("--bronze", {"type": Path, "default": BRONZE})
    modelo = ("--modelo", {"type": Path, "default": MODELO})
    relatorio = ("--relatorio", {"type": Path, "default": RELATORIO})
    novo(
        carregar,
        bronze,
        ("--anos", {"type": _anos, "default": range(2012, date.today().year + 1)}),
    )
    novo(
        transformar,
        base,
        bronze,
        ("--estados", {"type": int, "default": 27, "help": "quantos cada mês precisa ter"}),
    )
    novo(treinar, base, bronze, modelo, relatorio, ("--rodadas", {"type": int, "default": 1000}))
    novo(provisionar, bronze, modelo)
    novo(monitorar, modelo, ("clientes", {"type": Path}))
    novo(painel, base, relatorio, ("--saida", {"type": Path, "default": Path("painel/dados.json")}))
    novo(
        servir,
        modelo,
        ("--endereco", {"default": "127.0.0.1"}),
        ("--porta", {"type": int, "default": 8000}),
    )
    return ap


def main(argumentos: list[str] | None = None) -> int:
    for saida in (sys.stdout, sys.stderr):
        # O terminal do Windows ainda usa outra codificação e quebra o acento.
        if isinstance(saida, io.TextIOWrapper):
            saida.reconfigure(encoding="utf-8")
    args = _argumentos().parse_args(argumentos)
    try:
        return args.funcao(args)
    except (
        BaseAusente,
        CargaRecusada,
        ContratosInvalidos,
        ModeloInvalido,
        SerieInvalida,
        ValueError,
    ) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
