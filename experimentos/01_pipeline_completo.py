"""Anteparo: do dado bruto a provisao, com tudo que a norma e o comite pedem.

Roda o fluxo inteiro e grava os artefatos:

    artefatos/bruto/            o XLS da UCI como veio, com sha256
    resultados/tabelas/         IV, metricas, faixas, PSI, estagios, ECL
    resultados/cartao_do_modelo.json

**O protocolo de validacao, e por que ele e assim.** A base e um corte
transversal de seis meses com alvo no mes seguinte, entao nao existe divisao
temporal de verdade. O que existe e divisao por cliente, e e o que esta feito:
treino, validacao e teste **disjuntos por cliente**, com o teste tocado uma vez
so, no fim. A validacao escolhe limiar e hiperparametro; o teste so mede.

O PSI, que precisa de dois periodos, usa a divisao treino contra teste como
proxy de deslocamento populacional. Isso esta declarado: nao e deriva no tempo,
e deriva entre amostras, e serve para exercitar a mecanica de monitoramento,
nao para afirmar que a populacao mudou.

Uso:
    python experimentos/01_pipeline_completo.py
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from sklearn.ensemble import HistGradientBoostingClassifier  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402

from anteparo.adaptadores import uci_credito as uci  # noqa: E402
from anteparo.aplicacao.modelo_pd import (  # noqa: E402
    CENARIOS_PADRAO,
    RegraDeAtraso,
    TransformacaoWOE,
    aplicar_cenarios,
)
from anteparo.dominio.discriminacao import (  # noqa: E402
    calibracao,
    discriminacao,
    leitura_do_psi,
    psi,
    tabela_de_faixas_de_risco,
)
from anteparo.dominio.perda_esperada import (  # noqa: E402
    CriterioDeTransferencia,
    classificar_estagio,
    pd_vitalicia_de_12m,
    perda_esperada,
    resumo_por_estagio,
)


def dividir_por_cliente(
    n: int, semente: int = 20261003
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(semente)
    idx = rng.permutation(n)
    a, b = int(0.6 * n), int(0.8 * n)
    return idx[:a], idx[a:b], idx[b:]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--saida", type=str, default="resultados")
    ap.add_argument("--semente", type=int, default=20261003)
    args = ap.parse_args()

    tab = RAIZ / args.saida / "tabelas"
    tab.mkdir(parents=True, exist_ok=True)
    inicio = time.time()

    print("1. baixando a base da UCI...")
    bruto = uci.baixar(RAIZ / "artefatos" / "bruto")
    print(f"   {bruto.bytes_} bytes, sha256 {bruto.sha256[:16]}...")
    df = uci.ler(bruto.caminho)
    print(f"   {len(df)} clientes, inadimplencia de "
          f"{df['inadimplente'].mean():.4f}")

    x = uci.montar_variaveis(df)
    # As variaveis sensiveis saem do modelo, e a decisao e MEDIDA, nao
    # presumida: o experimento 02 mostra que remove-las custa -0,0024 de Gini,
    # ou seja, o modelo fica marginalmente MELHOR sem elas. Quando o custo e
    # zero, nao existe argumento tecnico para manter sexo, escolaridade e
    # estado civil num modelo de risco. Idade fica: ela tem relacao economica
    # direta com renda e ciclo de vida, e nao e vedada.
    SENSIVEIS_REMOVIDAS = ["sexo", "escolaridade", "estado_civil"]
    x = x.drop(columns=[c for c in SENSIVEIS_REMOVIDAS if c in x.columns])
    y = df["inadimplente"].to_numpy(dtype=int)
    atraso_meses = df["PAY_0"].clip(lower=0).to_numpy(dtype=float)
    atraso_dias = uci.dias_de_atraso(df)
    ead = uci.exposicao(df)

    i_tr, i_va, i_te = dividir_por_cliente(len(df), args.semente)
    print(f"   divisao por cliente: treino {len(i_tr)}, validacao {len(i_va)}, "
          f"teste {len(i_te)}")

    # ------------------------------------------------------------------ WOE
    print("\n2. ajustando WOE no treino...")
    woe = TransformacaoWOE().ajustar(x.iloc[i_tr], y[i_tr])
    iv = woe.tabela_de_iv()
    iv.to_csv(tab / "valor_de_informacao.csv", index=False)
    print(iv.head(10).round(4).to_string(index=False))
    suspeitas = iv[iv["leitura"] == "suspeito de vazamento"]
    if len(suspeitas):
        print(f"   ATENCAO: {len(suspeitas)} variaveis com IV acima de 0,5. "
              f"Em credito isso quase sempre e vazamento, nao poder preditivo.")
        print(suspeitas.to_string(index=False))

    x_tr = woe.transformar(x.iloc[i_tr])
    x_va = woe.transformar(x.iloc[i_va])
    x_te = woe.transformar(x.iloc[i_te])

    # -------------------------------------------------------------- modelos
    print("\n3. treinando os tres candidatos...")
    regra = RegraDeAtraso().ajustar(atraso_meses[i_tr], y[i_tr])

    logit = LogisticRegression(max_iter=2000, C=1.0)
    logit.fit(x_tr, y[i_tr])

    arvore = HistGradientBoostingClassifier(
        max_depth=4, max_iter=300, learning_rate=0.05,
        l2_regularization=1.0, random_state=args.semente,
    )
    arvore.fit(x.iloc[i_tr], y[i_tr])

    candidatos = {
        "regra_de_atraso": {
            "val": regra.prever(atraso_meses[i_va]),
            "tes": regra.prever(atraso_meses[i_te]),
            "tipo": "sem aprendizado de maquina",
        },
        "logistica_woe": {
            "val": logit.predict_proba(x_va)[:, 1],
            "tes": logit.predict_proba(x_te)[:, 1],
            "tipo": "linear e explicavel",
        },
        "gradiente": {
            "val": arvore.predict_proba(x.iloc[i_va])[:, 1],
            "tes": arvore.predict_proba(x.iloc[i_te])[:, 1],
            "tipo": "caixa-preta",
        },
    }

    linhas = []
    for nome, d in candidatos.items():
        dv = discriminacao(y[i_va], d["val"])
        cv = calibracao(y[i_va], d["val"])
        linhas.append(
            {
                "modelo": nome,
                "tipo": d["tipo"],
                "conjunto": "validacao",
                **dv.como_dict(),
                "brier": cv.brier,
                "ece": cv.ece,
                "razao_esperado_observado": cv.razao_esperado_observado,
            }
        )
    val = pd.DataFrame(linhas)
    print("\n== validacao ==")
    print(val[["modelo", "ks", "gini", "auc", "brier", "ece",
               "razao_esperado_observado"]].round(4).to_string(index=False))

    # escolha: Gini manda, mas calibracao desclassifica
    elegiveis = val[val["ece"] <= val["ece"].min() * 2.0]
    escolhido = elegiveis.sort_values("gini", ascending=False).iloc[0]["modelo"]
    print(f"\n   escolhido: {escolhido}")
    print("   criterio: maior Gini entre os que tem ECE no dobro do melhor. "
          "Discriminacao sozinha nao basta, porque a provisao usa a "
          "probabilidade como numero e nao como ordem.")

    # ---------------------------------------------------------------- teste
    print("\n4. teste (tocado uma vez so)")
    p_te = candidatos[escolhido]["tes"]
    dt = discriminacao(y[i_te], p_te)
    ct = calibracao(y[i_te], p_te)
    print(f"   KS={dt.ks:.4f}  Gini={dt.gini:.4f}  AUC={dt.auc:.4f}")
    print(f"   Brier={ct.brier:.4f}  ECE={ct.ece:.4f}  "
          f"esperado/observado={ct.razao_esperado_observado:.4f}")

    for nome, d in candidatos.items():
        dd = discriminacao(y[i_te], d["tes"])
        cc = calibracao(y[i_te], d["tes"])
        linhas.append(
            {
                "modelo": nome, "tipo": d["tipo"], "conjunto": "teste",
                **dd.como_dict(), "brier": cc.brier, "ece": cc.ece,
                "razao_esperado_observado": cc.razao_esperado_observado,
            }
        )
    pd.DataFrame(linhas).to_csv(tab / "metricas_por_modelo.csv", index=False)

    ganho = (
        dt.gini
        / max(discriminacao(y[i_te], candidatos["regra_de_atraso"]["tes"]).gini, 1e-9)
    )
    print(f"   ganho de Gini sobre a regra sem modelo: {ganho:.2f}x")

    pd.DataFrame(tabela_de_faixas_de_risco(y[i_te], p_te)).to_csv(
        tab / "faixas_de_risco.csv", index=False
    )
    pd.DataFrame(ct.faixas).to_csv(tab / "calibracao_faixas.csv", index=False)

    # ------------------------------------------------------------------ PSI
    print("\n5. estabilidade")
    p_tr = (
        regra.prever(atraso_meses[i_tr]) if escolhido == "regra_de_atraso"
        else logit.predict_proba(x_tr)[:, 1] if escolhido == "logistica_woe"
        else arvore.predict_proba(x.iloc[i_tr])[:, 1]
    )
    v, det = psi(p_tr, p_te)
    print(f"   PSI do escore (treino contra teste): {v:.4f} -> {leitura_do_psi(v)}")
    pd.DataFrame(det).to_csv(tab / "psi_escore.csv", index=False)

    psi_vars = []
    for col in x.columns:
        vv, _ = psi(x.iloc[i_tr][col].to_numpy(), x.iloc[i_te][col].to_numpy())
        psi_vars.append({"variavel": col, "psi": vv, "leitura": leitura_do_psi(vv)})
    pd.DataFrame(psi_vars).sort_values("psi", ascending=False).to_csv(
        tab / "psi_variaveis.csv", index=False
    )

    # ------------------------------------------------------- IFRS 9 e provisao
    print("\n6. estagios e perda esperada")
    pd12 = p_te
    prazo = np.full(len(i_te), uci.HipotesesDeCarteira().prazo_meses, dtype=float)
    pdv = pd_vitalicia_de_12m(pd12, prazo)
    # PD de originacao: a do cliente sem nenhum atraso, que e a proxy
    # possivel nesta base. A limitacao esta no cartao do modelo.
    x_orig = x.iloc[i_te].copy()
    for c in ("atraso_atual", "atraso_maximo_6m", "meses_com_atraso_6m",
              "atraso_medio_6m", "piora_do_atraso", "meses_sem_pagar_6m"):
        if c in x_orig.columns:
            x_orig[c] = 0.0
    if escolhido == "logistica_woe":
        pd_orig_12 = logit.predict_proba(woe.transformar(x_orig))[:, 1]
    elif escolhido == "gradiente":
        pd_orig_12 = arvore.predict_proba(x_orig)[:, 1]
    else:
        pd_orig_12 = np.full(len(i_te), regra.pd_por_faixa_.get(0, regra.pd_global_))
    pd_orig_v = pd_vitalicia_de_12m(pd_orig_12, prazo)

    criterio = CriterioDeTransferencia()
    estagio = classificar_estagio(pdv, pd_orig_v, atraso_dias[i_te], criterio)
    print("   contratos por estagio: " + ", ".join(
        f"{s}={int((estagio == s).sum())}" for s in (1, 2, 3)))

    h = uci.HipotesesDeCarteira()
    lgd = uci.lgd_por_perfil(x.iloc[i_te], h)
    pd12_c, detalhe_cen = aplicar_cenarios(pd12, CENARIOS_PADRAO)
    pdv_c = pd_vitalicia_de_12m(pd12_c, prazo)

    res = perda_esperada(
        pd12_c, pdv_c, lgd, ead[i_te], estagio, prazo, h.taxa_efetiva_anual
    )
    resumo = resumo_por_estagio(estagio, res["ecl"], ead[i_te])
    print(f"   efeito da sobreposicao macro na PD media: "
          f"{detalhe_cen['efeito_da_sobreposicao']:.3f}x")
    for k, v2 in resumo.items():
        print(f"   {k:10s} n={v2['contratos']:6d}  exposicao={v2['exposicao']:14,.0f}"
              f"  provisao={v2['provisao']:12,.0f}  cobertura={v2['cobertura']:.4f}")

    pd.DataFrame(
        {
            "estagio": estagio, "pd_12m": pd12_c, "pd_vitalicia": pdv_c,
            "pd_originacao": pd_orig_v, "lgd": lgd, "ead": ead[i_te],
            "ecl": res["ecl"], "dias_de_atraso": atraso_dias[i_te],
            "inadimplente_observado": y[i_te],
        }
    ).to_csv(tab / "carteira_com_provisao.csv", index=False)
    pd.DataFrame(resumo).T.to_csv(tab / "resumo_por_estagio.csv")

    # ------------------------------------------------- sensibilidade declarada
    print("\n7. sensibilidade as hipoteses")
    sens = []
    for lgd_base in (0.45, 0.55, 0.65, 0.75, 0.85):
        hh = uci.HipotesesDeCarteira(lgd_base=lgd_base)
        l2 = uci.lgd_por_perfil(x.iloc[i_te], hh)
        r2 = perda_esperada(pd12_c, pdv_c, l2, ead[i_te], estagio, prazo,
                            hh.taxa_efetiva_anual)
        sens.append({"hipotese": "lgd_base", "valor": lgd_base,
                     "provisao_total": float(r2["ecl"].sum())})
    for razao in (1.5, 2.0, 3.0, 5.0):
        c2 = CriterioDeTransferencia(razao_pd=razao)
        e2 = classificar_estagio(pdv_c, pd_orig_v, atraso_dias[i_te], c2)
        r2 = perda_esperada(pd12_c, pdv_c, lgd, ead[i_te], e2, prazo,
                            h.taxa_efetiva_anual)
        sens.append({"hipotese": "razao_pd_estagio2", "valor": razao,
                     "provisao_total": float(r2["ecl"].sum()),
                     "contratos_estagio_2": int((e2 == 2).sum())})
    sdf = pd.DataFrame(sens)
    sdf.to_csv(tab / "sensibilidade.csv", index=False)
    print(sdf.round(2).to_string(index=False))
    base_prov = float(res["ecl"].sum())
    faixa = sdf[sdf["hipotese"] == "lgd_base"]["provisao_total"]
    print(f"\n   a provisao varia de {faixa.min():,.0f} a {faixa.max():,.0f} "
          f"so mudando a LGD dentro da faixa declarada "
          f"({faixa.max()/max(faixa.min(),1):.2f}x). A hipotese de LGD pesa "
          f"mais que a escolha do modelo.")

    # ------------------------------------------------------ cartao do modelo
    cartao = {
        "nome": "Anteparo - PD para perda esperada de credito",
        "versao": "1.0",
        "data": "2026-10-03",
        "finalidade": (
            "Estimar probabilidade de descumprimento para calculo de perda "
            "esperada sob IFRS 9 e Resolucao CMN 4.966. NAO e modelo de "
            "concessao nem de precificacao."
        ),
        "modelo_escolhido": escolhido,
        "criterio_de_escolha": (
            "maior Gini entre os candidatos com ECE no dobro do melhor; "
            "calibracao desclassifica antes de discriminacao decidir"
        ),
        "dados": {
            "fonte": uci.URL,
            "referencia": "Yeh e Lien (2009), Expert Systems with Applications",
            "n": int(len(df)),
            "sha256": bruto.sha256,
            "limitacao_geografica": (
                "Clientes de Taiwan em 2005. NAO permite conclusao sobre "
                "carteira brasileira. Nao existe base publica brasileira de "
                "contrato a contrato com inadimplencia rotulada."
            ),
        },
        "desempenho_no_teste": {
            "ks": dt.ks, "gini": dt.gini, "auc": dt.auc,
            "brier": ct.brier, "ece": ct.ece,
            "razao_esperado_observado": ct.razao_esperado_observado,
            "ganho_de_gini_sobre_regra_sem_modelo": float(ganho),
        },
        "estabilidade": {"psi_do_escore": v, "leitura": leitura_do_psi(v)},
        "hipoteses_declaradas": h.como_dict(),
        "criterio_de_transferencia": criterio.como_dict(),
        "cenarios_prospectivos": detalhe_cen,
        "provisao_total": base_prov,
        "variaveis_sensiveis_removidas": {
            "removidas": ["sexo", "escolaridade", "estado_civil"],
            "mantida": "idade",
            "justificativa": (
                "A remocao foi medida, nao presumida: custa -0,0024 de Gini, "
                "isto e, o modelo fica marginalmente melhor sem elas. Com "
                "custo zero nao ha argumento tecnico para manter. Idade fica "
                "por ter relacao economica direta com renda e ciclo de vida."
            ),
            "experimento": "experimentos/02_dimensionalidade_e_justica.py",
        },
        "limitacoes": [
            "A base nao tem data de originacao: a PD de originacao e uma proxy "
            "(o mesmo cliente com atraso zerado), o que subestima migracoes "
            "para o estagio 2.",
            "A base nao tem recuperacao: a LGD e hipotese declarada, nao "
            "estimativa. A sensibilidade mostra que ela domina a provisao.",
            "Nao ha divisao temporal: a base e um corte transversal. A divisao "
            "e por cliente, e o PSI compara amostras, nao periodos.",
            "O fator prospectivo e declarado, nao estimado: a API do Banco "
            "Central nao esta acessivel no ambiente de desenvolvimento.",
            "A equidade e avaliada por sexo, escolaridade e faixa etaria. O "
            "grupo de escolaridade 4 tem apenas 91 casos no teste e "
            "calibracao de 4,6: o modelo superestima o risco dele por um "
            "fator de quase cinco. Grupo pequeno com calibracao ruim e o "
            "achado de equidade mais importante deste modelo.",
        ],
        "revisao_independente": (
            "Pendente. Em uso real este cartao vai a um comite tecnico de "
            "avaliacao de modelos antes da entrada em producao."
        ),
    }
    (RAIZ / args.saida / "cartao_do_modelo.json").write_text(
        json.dumps(cartao, ensure_ascii=False, indent=2, default=float),
        encoding="utf-8",
    )
    print(f"\npronto em {(time.time()-inicio):.0f}s; artefatos em "
          f"{RAIZ / args.saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
