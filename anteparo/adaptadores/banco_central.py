"""Carteira de crédito do Brasil, mês a mês, publicada pelo Banco Central.

O SCR.data sai em um zip por ano, com um CSV de 100 MB por mês. Guardar tudo
ocuparia 17 GB. Aqui cada mês vira um Parquet de uns 4 MB, somado sobre origem e
indexador, que o projeto não usa. A soma da carteira antes e depois precisa
bater, senão o mês é recusado.

O zip só é baixado de novo quando o ETag muda.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

BASE = "https://www.bcb.gov.br/pda/desig"
PRIMEIRO_ANO = 2012
PEDACO = 1024 * 1024
MAIOR_ZIP = 600 * 1024 * 1024
MAIOR_MES = 400 * 1024 * 1024
NOME_DO_MES = re.compile(r"scrdata_(\d{4})(0[1-9]|1[0-2])\.csv")

CHAVES = (
    "data_base",
    "uf",
    "segmento",
    "cliente",
    "cnae_ocupacao",
    "porte",
    "modalidade",
    "submodalidade",
)
VALORES = (
    "carteira_a_vencer",
    "vencido_de_15_ate_90_dias",
    "vencido_acima_de_90_dias",
    "carteira_ativa",
    "carteira_inadimplencia",
    "ativo_problematico",
)


class CargaRecusada(RuntimeError):
    """O arquivo não pode entrar: veio incompleto, trocado ou com soma diferente."""


class AnoNaoPublicado(CargaRecusada):
    """O Banco Central ainda não tem arquivo desse ano."""


@dataclass(frozen=True)
class Mes:
    nome: str
    linhas_na_origem: int
    linhas: int
    carteira_ativa: float


@dataclass(frozen=True)
class Recibo:
    ano: int
    url: str
    bytes: int
    sha256: str
    etag: str
    modificado_em: str
    baixado_em: str
    meses: list[dict]


def _numero(coluna: str) -> str:
    return f"replace(replace({coluna}, '.', ''), ',', '.')::double"


def compactar(csv: Path, destino: Path) -> Mes:
    """Soma o mês nas chaves usadas e grava em Parquet."""
    import duckdb

    chaves = ", ".join(CHAVES)
    somas = ", ".join(f"sum({_numero(v)}) as {v}" for v in VALORES)
    parcial = destino.with_suffix(".parcial")
    with duckdb.connect() as c:
        c.execute("set memory_limit = '1500MB'")
        c.execute("set preserve_insertion_order = false")
        c.execute(
            "create view origem as select * from read_csv(?, delim=';', header=true, all_varchar=true)".replace(
                "?", "'" + csv.as_posix().replace("'", "''") + "'"
            )
        )
        # -1 em número de operações é sigilo: o Banco Central não abre grupo
        # pequeno. Somar daria número negativo, então ele vira contagem de sigilo.
        c.execute(
            f"""create table mes as select {chaves}, {somas},
                sum(greatest(numero_de_operacoes::bigint, 0))::bigint as operacoes_abertas,
                count(*) filter (where numero_de_operacoes = '-1') as grupos_sob_sigilo
            from origem group by all"""
        )
        antes, linhas_antes = c.execute(
            f"select sum({_numero('carteira_ativa')}), count(*) from origem"
        ).fetchall()[0]
        depois, linhas = c.execute("select sum(carteira_ativa), count(*) from mes").fetchall()[0]
        if not linhas or abs(antes - depois) > max(1.0, antes * 1e-9):
            raise CargaRecusada(f"{csv.name}: a carteira somava {antes} e ficou {depois}")
        c.execute(
            f"copy (select * from mes order by {chaves}) to '{parcial.as_posix()}' "
            "(format parquet, compression zstd)"
        )
    os.replace(parcial, destino)
    return Mes(csv.stem, linhas_antes, linhas, round(depois, 2))


def _abrir(pedido: urllib.request.Request, tempo_limite: int):
    return urllib.request.urlopen(pedido, timeout=tempo_limite)


class Bronze:
    """Um Parquet por mês e um manifesto que diz de qual zip ele saiu."""

    def __init__(self, pasta: Path, abrir: Callable = _abrir, tempo_limite: int = 180) -> None:
        self.pasta = Path(pasta)
        self.abrir = abrir
        self.tempo_limite = tempo_limite

    @property
    def caminho_do_manifesto(self) -> Path:
        return self.pasta / "manifesto.json"

    def manifesto(self) -> dict[str, dict]:
        if not self.caminho_do_manifesto.exists():
            return {}
        return json.loads(self.caminho_do_manifesto.read_text(encoding="utf-8"))

    def baixar(self, ano: int) -> tuple[Recibo, bool]:
        """Devolve o recibo e se houve transferência."""
        if not PRIMEIRO_ANO <= ano <= 2100:
            raise ValueError(f"ano fora do intervalo: {ano}")
        anterior = self.manifesto().get(str(ano))
        url = f"{BASE}/scrdata_{ano}.zip"
        cabecalhos = {}
        if anterior and all(
            (self.pasta / f"{m['nome']}.parquet").exists() for m in anterior["meses"]
        ):
            cabecalhos["If-None-Match"] = anterior["etag"]
        try:
            resposta = self.abrir(
                urllib.request.Request(url, headers=cabecalhos), self.tempo_limite
            )
        except urllib.error.HTTPError as exc:
            if exc.code == 304 and anterior:
                return Recibo(**anterior), False
            if exc.code == 404:
                raise AnoNaoPublicado(f"{ano}: o Banco Central não tem arquivo desse ano") from exc
            raise
        self.pasta.mkdir(parents=True, exist_ok=True)
        with resposta, tempfile.TemporaryDirectory(dir=self.pasta) as temporaria:
            pasta = Path(temporaria)
            total, sha = self._receber(resposta, pasta / "ano.zip")
            meses = self._extrair(pasta / "ano.zip", ano)
            recibo = Recibo(
                ano=ano,
                url=url,
                bytes=total,
                sha256=sha,
                etag=resposta.headers.get("ETag", ""),
                modificado_em=resposta.headers.get("Last-Modified", ""),
                baixado_em=datetime.now(UTC).isoformat(timespec="seconds"),
                meses=[asdict(m) for m in meses],
            )
        self._registrar(recibo)
        return recibo, True

    def _receber(self, resposta, destino: Path) -> tuple[int, str]:
        resumo, total = hashlib.sha256(), 0
        with destino.open("wb") as saida:
            while pedaco := resposta.read(PEDACO):
                total += len(pedaco)
                if total > MAIOR_ZIP:
                    raise CargaRecusada("o zip passou do limite")
                resumo.update(pedaco)
                saida.write(pedaco)
        anunciado = resposta.headers.get("Content-Length")
        if anunciado is not None and int(anunciado) != total:
            raise CargaRecusada(f"anunciou {anunciado} bytes e vieram {total}")
        if not zipfile.is_zipfile(destino):
            raise CargaRecusada("a resposta não é um zip")
        return total, resumo.hexdigest()

    def _extrair(self, arquivo: Path, ano: int) -> list[Mes]:
        meses = []
        with zipfile.ZipFile(arquivo) as z:
            for item in sorted(z.infolist(), key=lambda i: i.filename):
                nome = NOME_DO_MES.fullmatch(item.filename)
                # Nome com pasta ou "..", e tamanho anunciado fora do normal, são os
                # dois jeitos clássicos de um zip escrever onde não deve ou encher o disco.
                if not nome or int(nome[1]) != ano or item.file_size > MAIOR_MES:
                    raise CargaRecusada(f"conteúdo inesperado no zip: {item.filename!r}")
                csv = arquivo.parent / item.filename
                with z.open(item) as origem, csv.open("wb") as saida:
                    shutil.copyfileobj(origem, saida, PEDACO)
                meses.append(compactar(csv, self.pasta / f"{csv.stem}.parquet"))
                csv.unlink()
        if not meses:
            raise CargaRecusada("zip sem nenhum mês")
        return meses

    def _registrar(self, recibo: Recibo) -> None:
        manifesto = self.manifesto()
        manifesto[str(recibo.ano)] = asdict(recibo)
        texto = json.dumps(manifesto, ensure_ascii=False, indent=2, sort_keys=True)
        self.caminho_do_manifesto.write_text(texto + "\n", encoding="utf-8")
