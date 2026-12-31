"""Anteparo, parte 2: dimensionalidade, perda na reducao e equidade.

Quatro perguntas que um modelo de provisao precisa responder antes de ir a
comite, e que raramente aparecem juntas:

1. **cabe?** quantos eventos existem por variavel, e o que acontece quando
   entra uma categoria de alta cardinalidade;
2. **quanto se perde ao cortar?** a curva de Gini por numero de variaveis, com
   o cotovelo declarado antes de olhar o resultado;
3. **o modelo serve para operar?** precisao, revocacao e F1 no limiar em que
   ele seria usado, e nao so KS e Gini;
4. **e justo?** as tres medidas de equidade, com a escolhida declarada, porque
   elas sao incompativeis entre si por teorema.

Uso:
    python experimentos/02_dimensionalidade_e_justica.py
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import (  # noqa: E402
    f1_score,
    precision_score,
    recall_score,
)

from anteparo.adaptadores import uci_credito as uci  # noqa: E402
from anteparo.aplicacao.dimensionalidade import (  # noqa: E402
    RegraDeEventosPorVariavel,
    cotovelo,
    curva_de_reducao,
    custo_da_cardinalidade,
    redundancia,
)
from anteparo.aplicacao.modelo_pd import TransformacaoWOE  # noqa: E402
from anteparo.dominio.discriminacao import discriminacao  # noqa: E402
from anteparo.dominio.justica import avaliar_por_grupo, resumo_de_justica  # noqa: E402

# Declaracao de origem de cada variavel. E isto, e nao o valor de informacao,
# que detecta vazamento: uma variavel vaza quando usa informacao posterior ao
# desfecho, e isso so se sabe olhando de onde ela veio.
ORIGEM = {
    "limite": "cadastro, anterior ao desfecho",
    "idade": "cadastro, anterior ao desfecho",
    "sexo": "cadastro, anterior ao desfecho (SENSIVEL)",
    "escolaridade": "cadastro, anterior ao desfecho (SENSIVEL)",
    "estado_civil": "cadastro, anterior ao desfecho (SENSIVEL)",
    "atraso_atual": "comportamento ate o mes de referencia",
    "atraso_maximo_6m": "comportamento dos 6 meses anteriores",
    "meses_com_atraso_6m": "comportamento dos 6 meses anteriores",
    "atraso_medio_6m": "comportamento dos 6 meses anteriores",
    "piora_do_atraso": "comportamento dos 6 meses anteriores",
    "utilizacao": "fatura do mes de referencia",
    "utilizacao_media_6m": "faturas dos 6 meses anteriores",
    "fatura_atual": "fatura do mes de referencia",
    "pagamento_atual": "pagamento do mes de referencia",
    "razao_de_pagamento": "fatura e pagamento do mes de referencia",
    "meses_sem_pagar_6m": "pagamentos dos 6 meses anteriores",
    "tendencia_da_fatura": "faturas dos 6 meses anteriores",
}
SENSIVEIS = ["sexo", "escolaridade", "estado_civil", "idade"]


def ajustar_logistica(x_tr, y_tr, x_te):
    m = LogisticRegression(max_iter=2000, C=1.0)
    m.fit(x_tr, y_tr)
    return m.predict_proba(x_te)[:, 1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--saida", type=str, default="resultados")
    ap.add_argument("--semente", type=int, default=20261003)
    ap.add_argument("--fracao-minima-do-gini", type=float, default=0.95)
    args = ap.parse_args()

    tab = RAIZ / args.saida / "tabelas"
    tab.mkdir(parents=True, exist_ok=True)

    bruto = uci.baixar(RAIZ / "artefatos" / "bruto")
    df = uci.ler(bruto.caminho)
    x = uci.montar_variaveis(df)
    y = df["inadimplente"].to_numpy(dtype=int)

    rng = np.random.default_rng(args.semente)
    idx = rng.permutation(len(df))
    a, b = int(0.6 * len(df)), int(0.8 * len(df))
    i_tr, i_te = idx[:a], idx[b:]

    woe = TransformacaoWOE().ajustar(x.iloc[i_tr], y[i_tr])
    x_tr = woe.transformar(x.iloc[i_tr])
    x_te = woe.transformar(x.iloc[i_te])

    saida: dict = {}

    # ----------------------------------------- 1. eventos por variavel
    print("== maldicao da dimensionalidade ==")
    regra = RegraDeEventosPorVariavel()
    epv = regra.avaliar(int(y[i_tr].sum()), x.shape[1])
    print(f"  {epv['n_eventos']} eventos / {epv['n_variaveis']} variaveis = "
          f"{epv['eventos_por_variavel']:.1f} por variavel -> {epv['leitura']}")
    print(f"  no limite de {regra.minimo} por variavel, caberiam "
          f"{epv['variaveis_maximas_no_minimo']} variaveis")
    saida["eventos_por_variavel"] = epv

    card = custo_da_cardinalidade([2, 5, 27, 100, 5570], len(i_tr))
    card.to_csv(tab / "custo_da_cardinalidade.csv", index=False)
    print("\n  custo de codificar categoria em indicadoras (treino com "
          f"{len(i_tr)} linhas):")
    print(card.to_string(index=False))
    print("  5.570 e o numero de municipios do Brasil. Com indicadoras, cada "
          "municipio vira uma coluna e a maioria fica com menos de 30 casos.")
    saida["custo_da_cardinalidade"] = card.to_dict(orient="records")

    # ----------------------------------------- 2. perda na reducao
    print("\n== perda de informacao na reducao ==")
    ordem = woe.tabela_de_iv()["variavel"].tolist()
    curva = curva_de_reducao(x_tr, y[i_tr], x_te, y[i_te], ordem, ajustar_logistica)
    curva.to_csv(tab / "curva_de_reducao.csv", index=False)
    cot = cotovelo(curva, args.fracao_minima_do_gini)
    print(curva[["n_variaveis", "variavel_acrescentada", "gini",
                 "fracao_do_gini_completo", "ganho_marginal_gini"]]
          .round(4).to_string(index=False))
    print(f"\n  cotovelo a {args.fracao_minima_do_gini:.0%} do Gini completo: "
          f"{cot['n_variaveis']} variaveis, perda de {cot['perda_relativa']:.2%}, "
          f"{cot['variaveis_descartadas']} descartadas")
    saida["reducao"] = {"cotovelo": cot, "curva": curva.to_dict(orient="records")}

    red = redundancia(x_tr, woe.iv_)
    red.to_csv(tab / "redundancia.csv", index=False)
    print(f"\n  {len(red)} pares com correlacao de WOE acima de 0,70:")
    if len(red):
        print(red.head(8).round(3).to_string(index=False))
        print("  valor de informacao nao soma entre variaveis correlacionadas: "
              "cinco copias da mesma informacao nao valem cinco vezes mais.")
    saida["redundancia"] = red.to_dict(orient="records")

    # ----------------------------------------- 3. metricas de classificacao
    print("\n== metricas de classificacao no limiar de operacao ==")
    p_te = ajustar_logistica(x_tr, y[i_tr], x_te)
    d = discriminacao(y[i_te], p_te)
    linhas = []
    for limiar in (0.20, 0.30, 0.50):
        pred = (p_te >= limiar).astype(int)
        linhas.append(
            {
                "limiar": limiar,
                "acuracia": float((pred == y[i_te]).mean()),
                "precisao": float(precision_score(y[i_te], pred, zero_division=0)),
                "revocacao": float(recall_score(y[i_te], pred, zero_division=0)),
                "f1": float(f1_score(y[i_te], pred, zero_division=0)),
                "marcados": float(pred.mean()),
            }
        )
    mt = pd.DataFrame(linhas)
    mt.to_csv(tab / "metricas_por_limiar.csv", index=False)
    print(mt.round(4).to_string(index=False))
    print(f"  KS={d.ks:.4f}  Gini={d.gini:.4f}  AUC={d.auc:.4f}")
    print("  a acuracia sobe quando o limiar sobe porque a classe e rara: "
          f"prever 'ninguem inadimple' acerta {1 - y[i_te].mean():.1%}. "
          "E por isso que acuracia nao decide nada aqui.")
    saida["metricas_por_limiar"] = mt.to_dict(orient="records")

    # ----------------------------------------- 4. vazamento pela origem
    nao_declaradas = [c for c in x.columns if c not in ORIGEM]
    saida["vazamento"] = {
        "variaveis_sem_origem_declarada": nao_declaradas,
        "todas_anteriores_ao_desfecho": len(nao_declaradas) == 0,
        "origem": ORIGEM,
    }
    print(f"\n== vazamento ==\n  variaveis sem origem declarada: "
          f"{len(nao_declaradas)}")

    # ----------------------------------------- 5. justica
    print("\n== equidade por grupo ==")
    limiar_operacional = float(np.quantile(p_te, 0.80))
    grupos = {
        "sexo": df["SEX"].to_numpy()[i_te],
        "escolaridade": df["EDUCATION"].clip(1, 4).to_numpy()[i_te],
        "faixa_etaria": pd.cut(
            df["AGE"].to_numpy()[i_te], [0, 30, 40, 50, 200],
            labels=["ate 30", "31 a 40", "41 a 50", "acima de 50"],
        ).astype(str),
    }
    justica = {}
    for nome, g in grupos.items():
        ms = avaliar_por_grupo(y[i_te], p_te, g, limiar_operacional)
        r = resumo_de_justica(ms)
        justica[nome] = r
        print(f"\n  {nome}:")
        for m in ms:
            print(f"    grupo {m.grupo:12s} n={m.n:5d} evento={m.taxa_de_evento:.3f} "
                  f"escore={m.escore_medio:.3f} calib={m.calibracao_observada:.3f} "
                  f"AUC={m.auc:.3f}")
        if "paridade_demografica" in r:
            print(f"    razao de impacto={r['paridade_demografica']['razao_de_impacto']:.3f} "
                  f"(quatro quintos: "
                  f"{'passa' if r['paridade_demografica']['passa_regra_dos_quatro_quintos'] else 'NAO passa'})")
            print(f"    amplitude de calibracao entre grupos="
                  f"{r['calibracao_por_grupo']['amplitude']:.3f}")
    saida["justica"] = justica

    # ----------------------------------------- 6. custo de remover sensiveis
    print("\n== custo de remover as variaveis sensiveis ==")
    sem = [c for c in x.columns if c not in SENSIVEIS]
    woe2 = TransformacaoWOE().ajustar(x.iloc[i_tr][sem], y[i_tr])
    p2 = ajustar_logistica(
        woe2.transformar(x.iloc[i_tr][sem]), y[i_tr], woe2.transformar(x.iloc[i_te][sem])
    )
    d2 = discriminacao(y[i_te], p2)
    print(f"  com sensiveis:  Gini={d.gini:.4f}  AUC={d.auc:.4f}")
    print(f"  sem sensiveis:  Gini={d2.gini:.4f}  AUC={d2.auc:.4f}")
    print(f"  custo da remocao: {(d.gini - d2.gini):.4f} de Gini "
          f"({(1 - d2.gini/max(d.gini,1e-9)):.2%})")
    # o vies volta por procuracao? mede quanto o sexo ainda e previsivel
    # a partir do escore do modelo SEM sexo
    from anteparo.dominio.discriminacao import auc_mann_whitney

    sexo_bin = (df["SEX"].to_numpy()[i_te] == 2).astype(int)
    auc_proc = auc_mann_whitney(sexo_bin, p2)
    print(f"  o escore do modelo SEM sexo ainda separa sexo com AUC="
          f"{auc_proc:.3f} (0,5 seria independencia). Remover a variavel nao "
          f"remove a informacao: ela volta por procuracao.")
    saida["custo_de_remover_sensiveis"] = {
        "gini_com": d.gini, "gini_sem": d2.gini,
        "perda_absoluta": d.gini - d2.gini,
        "perda_relativa": 1 - d2.gini / max(d.gini, 1e-9),
        "auc_do_escore_sem_sexo_para_prever_sexo": auc_proc,
        "leitura": (
            "Remover a variavel sensivel nao remove o vies: ele volta por "
            "procuracao atraves das variaveis correlacionadas, e fica mais "
            "dificil de detectar. Medir e condicao para decidir."
        ),
    }

    (RAIZ / args.saida / "dimensionalidade_e_justica.json").write_text(
        json.dumps(saida, ensure_ascii=False, indent=2, default=float),
        encoding="utf-8",
    )
    print(f"\nartefatos em {RAIZ / args.saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
