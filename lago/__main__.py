"""python -m lago montar | conferir"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import carga, paridade, sessao
from .contrato import ContratoQuebrado
from .qualidade import DadoRecusado
from .tabelas import Lago


def main(argumentos: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="lago", description=__doc__)
    p.add_argument("comando", choices=("montar", "conferir"))
    p.add_argument("--bronze", type=Path, default=Path("dados/bronze"))
    p.add_argument("--lago", type=Path, default=Path("dados/lago"))
    p.add_argument("--base", type=Path, default=Path("dados/anteparo.duckdb"))
    p.add_argument("--meses", nargs="*", help="AAAAMM; sem nada, todos")
    p.add_argument("--estados", type=int, default=27)
    p.add_argument("--memoria", default="2g")
    a = p.parse_args(argumentos)

    s = sessao.abrir(memoria=a.memoria)
    lago = Lago(s, a.lago.resolve().as_posix())
    try:
        if a.comando == "montar":
            inicio = time.perf_counter()
            r = carga.montar(s, a.bronze, lago, a.meses, a.estados)
            segundos = round(time.perf_counter() - inicio, 1)
            print(json.dumps({**r.__dict__, "segundos": segundos}, ensure_ascii=False))
            return 0
        diferencas = [paridade.comparar(m, lago.ler(f"marts.{m}"), a.base) for m in paridade.MARTS]
        for d in diferencas:
            print(json.dumps(d.__dict__, ensure_ascii=False))
        return 0 if all(d.igual for d in diferencas) else 1
    except (ContratoQuebrado, DadoRecusado, FileNotFoundError) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    finally:
        s.stop()


if __name__ == "__main__":
    raise SystemExit(main())
