#!/usr/bin/env python3
"""Compara a mediana das projecoes anuais do Focus com o resultado efetivo.

Entradas : data/raw/focus_*.json (API Olinda) e data/raw/sgs_*.json (SGS/BCB)
Saidas   : data/processado/*.csv, assets/*.png e docs/data.json

Regras de metodo (tambem descritas no dashboard e no README):
  * projecao = mediana dos respondentes do Focus para o ano de referencia;
  * realizado = serie do SGS (IPCA: composicao dos meses; Selic e cambio: ultimo
    valor do ano; PIB: taxa anual publicada pelo IBGE);
  * horizonte = meses entre a data da pesquisa e 31/12 do ano de referencia;
  * 2026 fica fora das metricas de erro porque o ano nao fechou (IPCA ate
    novembro, cambio e Selic no ultimo dado disponivel, PIB ainda sem
    divulgacao); aparece em uma secao separada, "em andamento".
"""
import json, os
from datetime import date, datetime

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(BASE, "data", "raw")
PROC = os.path.join(BASE, "data", "processado")
ASSETS = os.path.join(BASE, "assets")
DOCS = os.path.join(BASE, "docs")
os.makedirs(PROC, exist_ok=True); os.makedirs(ASSETS, exist_ok=True); os.makedirs(DOCS, exist_ok=True)

HOJE = date.today()
ANO_METRICAS_FINAL = 2025
ANO_EM_ANDAMENTO = 2026
PRIMEIRO_ANO = 2000

IND = {
    "IPCA":  {"slug": "ipca",   "unidade": "p.p.",    "cor": "#2ee6a8", "fmt": "p.p."},
    "Selic": {"slug": "selic",  "unidade": "p.p.",    "cor": "#6ea8fe", "fmt": "p.p."},
    "Câmbio":{"slug": "cambio", "unidade": "R$/US$",  "cor": "#ffb454", "fmt": "R$"},
    "PIB":   {"slug": "pib",    "unidade": "p.p.",    "cor": "#c792ea", "fmt": "p.p."},
}
ORDEM = ["IPCA", "Selic", "Câmbio", "PIB"]

BG = "#080c11"; CARD = "#111a23"; LINE = "#1d2a36"; TXT = "#e8eef5"; MUTED = "#93a2b1"


# ---------------------------------------------------------------- carregamento
def carrega_focus():
    partes = []
    for nome, cfg in IND.items():
        d = json.load(open(os.path.join(RAW, "focus_%s.json" % cfg["slug"]), encoding="utf-8"))
        df = pd.DataFrame(d["value"])
        df = df[df["baseCalculo"] == 0].copy()          # baseCalculo 1 duplica a mesma linha
        df = df.drop_duplicates(["Data", "DataReferencia"])
        df["indicador"] = nome
        df["data"] = pd.to_datetime(df["Data"])
        df["ano_ref"] = df["DataReferencia"].astype(int)
        partes.append(df[["indicador", "data", "ano_ref", "Mediana", "Media", "Minimo",
                          "Maximo", "numeroRespondentes"]])
    df = pd.concat(partes, ignore_index=True)
    df = df[df["data"].dt.date <= HOJE]
    return df.rename(columns={"Mediana": "mediana", "Media": "media", "Minimo": "minimo",
                              "Maximo": "maximo", "numeroRespondentes": "respondentes"})


def carrega_sgs(codigo):
    d = json.load(open(os.path.join(RAW, "sgs_%d_%s.json" % (
        codigo, {433: "ipca_mensal", 432: "selic_meta", 1: "cambio_dolar", 7326: "pib_anual"}[codigo])),
        encoding="utf-8"))
    df = pd.DataFrame(d["value"])
    df["data"] = pd.to_datetime(df["data"], format="%d/%m/%Y")
    df["valor"] = df["valor"].astype(float)
    return df.sort_values("data")


def realizado():
    out = {}
    # IPCA: composicao dos 12 meses do ano
    ipca = carrega_sgs(433)
    ipca["ano"] = ipca["data"].dt.year
    reg = []
    for ano, g in ipca.groupby("ano"):
        g = g.sort_values("data")
        if len(g) == 0:
            continue
        valor = (np.prod(1 + g["valor"].values / 100) - 1) * 100
        reg.append({"ano": int(ano), "valor": valor, "data": g["data"].iloc[-1].date().isoformat(),
                    "meses": len(g), "completo": len(g) == 12})
    out["IPCA"] = pd.DataFrame(reg)

    # Selic e cambio: ultimo valor do ano
    for nome, codigo in (("Selic", 432), ("Câmbio", 1)):
        s = carrega_sgs(codigo); s["ano"] = s["data"].dt.year
        reg = []
        for ano, g in s.groupby("ano"):
            reg.append({"ano": int(ano), "valor": float(g["valor"].iloc[-1]),
                        "data": g["data"].iloc[-1].date().isoformat(), "meses": 12,
                        "completo": True})
        out[nome] = pd.DataFrame(reg)

    # PIB: taxa anual publicada
    p = carrega_sgs(7326); p["ano"] = p["data"].dt.year
    out["PIB"] = pd.DataFrame([{"ano": int(r.ano), "valor": float(r.valor),
                                "data": r.data.date().isoformat(), "meses": 12, "completo": True}
                               for r in p.itertuples()])
    return out


# ---------------------------------------------------------------- metricas
def estat(err):
    e = np.asarray(err, dtype=float)
    if len(e) == 0:
        return {"n": 0, "mae": None, "rmse": None, "vies": None, "mediana": None,
                "max_abs": None, "ano_max": None}
    i = int(np.argmax(np.abs(e)))
    return {"n": int(len(e)), "mae": float(np.mean(np.abs(e))), "rmse": float(np.sqrt(np.mean(e ** 2))),
            "vies": float(np.mean(e)), "mediana": float(np.median(e)),
            "max_abs": float(np.abs(e[i]))}


def main():
    focus = carrega_focus()
    real = realizado()

    proj_rows, ano_rows, metr_rows, resumo, dispersao, horizonte, evolucao = [], [], [], {}, {}, {}, {}
    for nome in ORDEM:
        cfg = IND[nome]
        r = real[nome]
        r = r[(r["ano"] >= PRIMEIRO_ANO) & (r["ano"] <= ANO_METRICAS_FINAL) & r["completo"]]
        realizados = dict(zip(r["ano"], r["valor"]))
        realizados_data = dict(zip(r["ano"], r["data"]))

        f = focus[focus["indicador"] == nome].copy()
        f = f[f["ano_ref"].between(PRIMEIRO_ANO, ANO_EM_ANDAMENTO)]

        # tabela longa de projecoes usadas
        usadas = []
        for ano in sorted(realizados):
            fim = date(ano, 12, 31)
            g = f[(f["ano_ref"] == ano) &
                  (f["data"].dt.date >= date(ano - 1, 1, 1)) &
                  (f["data"].dt.date <= fim)].copy()
            if g.empty:
                continue
            g["dias_ate_fim"] = [(fim - d).days for d in g["data"].dt.date]
            g["horizonte"] = np.clip(np.round(g["dias_ate_fim"] / 30.44), 0, 24).astype(int)
            g["realizado"] = realizados[ano]
            g["erro"] = g["mediana"] - g["realizado"]
            usadas.append(g)
        if not usadas:
            continue
        u = pd.concat(usadas, ignore_index=True)
        proj_rows.append(u[["indicador", "data", "ano_ref", "mediana", "media", "minimo",
                            "maximo", "respondentes", "horizonte", "realizado", "erro"]])

        # erro por horizonte
        hh = []
        for h, g in u.groupby("horizonte"):
            s = estat(g["erro"])
            s.update({"indicador": nome, "meses": int(h)})
            hh.append(s)
        horizonte[nome] = sorted(hh, key=lambda x: x["meses"])
        metr_rows.extend(hh)

        # snapshots por ano
        linhas, disp = [], []
        for ano in sorted(realizados):
            g = u[u["ano_ref"] == ano]
            if g.empty:
                continue
            def snap(limite):
                s = g[g["data"].dt.date <= limite]
                return float(s.sort_values("data")["mediana"].iloc[-1]) if not s.empty else None
            ini = snap(date(ano, 1, 31)); meio = snap(date(ano, 6, 30))
            t3 = snap(date(ano, 9, 30)); ves = snap(date(ano, 12, 31))
            rr = realizados[ano]
            linha = {"indicador": nome, "ano": ano, "inicio": ini, "meio": meio,
                     "tres_meses": t3, "vespera": ves, "realizado": rr,
                     "erro_inicio": None if ini is None else ini - rr,
                     "erro_meio": None if meio is None else meio - rr,
                     "erro_3m": None if t3 is None else t3 - rr,
                     "erro_vespera": None if ves is None else ves - rr,
                     "data_realizado": realizados_data[ano]}
            linhas.append(linha)
            if ini is not None:
                disp.append({"ano": ano, "proj": ini, "real": rr, "erro": ini - rr})
        ano_rows.extend(linhas)
        dispersao[nome] = disp

        def metricas(col):
            vals = [l[col] for l in linhas if l[col] is not None]
            return estat(vals)
        mi, m3, mm, mv = metricas("erro_inicio"), metricas("erro_3m"), metricas("erro_meio"), metricas("erro_vespera")
        h1 = u[u["horizonte"] == 1]["erro"]
        m1 = estat(h1.tolist()) if len(h1) else None
        erros_ini = [l["erro_inicio"] for l in linhas if l["erro_inicio"] is not None]
        resumo[nome] = {"anos": len(linhas), "mae_inicio": mi["mae"], "mae_meio": mm["mae"],
                        "mae_3m": m3["mae"], "mae_vespera": mv["mae"], "mae_1m": m1["mae"] if m1 else None,
                        "vies_inicio": mi["vies"], "rmse_inicio": mi["rmse"],
                        "maior_erro": mi["max_abs"],
                        "ano_maior_erro": max((l for l in linhas if l["erro_inicio"] is not None),
                                              key=lambda l: abs(l["erro_inicio"]))["ano"],
                        "anos_abaixo": int(sum(1 for e in erros_ini if e < 0)),
                        "anos_acima": int(sum(1 for e in erros_ini if e > 0)),
                        "mediana_abs_inicio": float(np.median(np.abs(erros_ini))),
                        "unidade": cfg["unidade"]}

        # evolucao da projecao de 2026 (e do ano anterior, para mostrar o horizonte)
        g = f[f["ano_ref"] == ANO_EM_ANDAMENTO].sort_values("data")
        g = g[g["data"].dt.date >= date(ANO_EM_ANDAMENTO - 1, 1, 1)]
        evolucao[nome] = {"datas": [d.date().isoformat() for d in g["data"]],
                          "proj": [float(x) for x in g["mediana"]]}
        r26 = real[nome]
        r26 = r26[r26["ano"] == ANO_EM_ANDAMENTO]
        if not r26.empty:
            row = r26.iloc[0]
            evolucao[nome].update({"realizado_parcial": float(row["valor"]),
                                   "realizado_data": row["data"],
                                   "realizado_meses": int(row["meses"]),
                                   "realizado_completo": bool(row["completo"])})
        else:
            evolucao[nome].update({"realizado_parcial": None})

    proj = pd.concat(proj_rows, ignore_index=True)
    anos = pd.DataFrame(ano_rows)
    metr = pd.DataFrame(metr_rows)

    # ------------------------------------------------------------ CSV
    proj.rename(columns={"data": "data_pesquisa", "ano_ref": "ano_referencia"}).to_csv(
        os.path.join(PROC, "projecoes.csv"), index=False, float_format="%.4f")
    anos.to_csv(os.path.join(PROC, "erro_por_ano.csv"), index=False, float_format="%.4f")
    metr[["indicador", "meses", "n", "mae", "rmse", "vies", "mediana", "max_abs"]].to_csv(
        os.path.join(PROC, "metricas_horizonte.csv"), index=False, float_format="%.4f")
    pd.DataFrame([dict(indicador=k, **v) for k, v in resumo.items()]).to_csv(
        os.path.join(PROC, "resumo.csv"), index=False, float_format="%.4f")
    real_out = pd.concat([v.assign(indicador=k) for k, v in real.items()], ignore_index=True)
    real_out[real_out["ano"] >= PRIMEIRO_ANO].to_csv(
        os.path.join(PROC, "realizado.csv"), index=False, float_format="%.4f")

    # ------------------------------------------------------------ graficos
    plt.rcParams.update({
        "figure.facecolor": BG, "axes.facecolor": BG, "savefig.facecolor": BG,
        "text.color": TXT, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
        "axes.edgecolor": LINE, "grid.color": LINE, "font.family": "DejaVu Sans",
    })

    def fmt_num(v, unidade):
        return ("R$ %.2f" % v) if unidade == "R$/US$" else ("%.2f p.p." % v)

    # 1) erro absoluto medio por horizonte
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.2), dpi=170)
    for ax, nome in zip(axes.ravel(), ORDEM):
        cfg = IND[nome]; d = [x for x in horizonte[nome] if 0 <= x["meses"] <= 12]
        x = [p["meses"] for p in d]; y = [p["mae"] for p in d]
        ax.plot(x, y, color=cfg["cor"], lw=2.2, marker="o", ms=3.5)
        ax.set_title(nome, color=TXT, fontsize=12, loc="left", pad=8)
        ax.set_xlabel("meses antes do fim do ano")
        ax.set_ylabel("erro absoluto médio (%s)" % cfg["unidade"])
        ax.invert_xaxis(); ax.grid(alpha=.35, lw=.6); ax.set_axisbelow(True)
        ax.tick_params(labelsize=8.5)
        for s in ("top", "right"): ax.spines[s].set_visible(False)
    fig.suptitle("Erro absoluto médio do Focus por horizonte — 2000 a 2025",
                 color=TXT, fontsize=13, x=.012, ha="left")
    fig.text(.012, .015, "Fonte: BCB (Focus/Expectativas e SGS). Cada ponto agrega todos os anos com projeção disponível.",
             color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, .03, 1, .95))
    fig.savefig(os.path.join(ASSETS, "erro_por_horizonte.png")); plt.close(fig)

    # 2) vies por horizonte
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.2), dpi=170)
    for ax, nome in zip(axes.ravel(), ORDEM):
        cfg = IND[nome]; d = [x for x in horizonte[nome] if 0 <= x["meses"] <= 12]
        x = [p["meses"] for p in d]; y = [p["vies"] for p in d]
        ax.axhline(0, color=MUTED, lw=1, ls=(0, (4, 3)))
        ax.plot(x, y, color=cfg["cor"], lw=2.2, marker="o", ms=3.5)
        ax.fill_between(x, 0, y, color=cfg["cor"], alpha=.12)
        ax.set_title(nome, color=TXT, fontsize=12, loc="left", pad=8)
        ax.set_xlabel("meses antes do fim do ano")
        ax.set_ylabel("viés médio, %s" % cfg["unidade"])
        ax.invert_xaxis(); ax.grid(alpha=.35, lw=.6); ax.set_axisbelow(True)
        ax.tick_params(labelsize=8.5)
        for s in ("top", "right"): ax.spines[s].set_visible(False)
    fig.suptitle("Viés do Focus por horizonte — 2000 a 2025",
                 color=TXT, fontsize=13, x=.012, ha="left")
    fig.text(.012, .015, "Viés positivo = projeção acima do realizado, em média. Fonte: BCB (Focus e SGS).",
             color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, .03, 1, .95))
    fig.savefig(os.path.join(ASSETS, "vies_por_horizonte.png")); plt.close(fig)

    # 3) projetado vs realizado (inicio do ano)
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.6), dpi=170)
    for ax, nome in zip(axes.ravel(), ORDEM):
        cfg = IND[nome]; d = dispersao[nome]
        xs = [p["real"] for p in d]; ys = [p["proj"] for p in d]
        lo = min(min(xs), min(ys)); hi = max(max(xs), max(ys))
        pad = (hi - lo) * .07
        ax.plot([lo - pad, hi + pad], [lo - pad, hi + pad], color=MUTED, lw=1, ls=(0, (4, 3)))
        ax.scatter(xs, ys, s=34, color=cfg["cor"], edgecolor="none", alpha=.9, zorder=3)
        ax.set_xlim(lo - pad, hi + pad); ax.set_ylim(lo - pad, hi + pad)
        ax.set_title(nome, color=TXT, fontsize=12, loc="left", pad=8)
        ax.set_xlabel("realizado"); ax.set_ylabel("projeção no início do ano")
        ax.grid(alpha=.3, lw=.6); ax.set_axisbelow(True); ax.tick_params(labelsize=8.5)
        for s in ("top", "right"): ax.spines[s].set_visible(False)
    fig.suptitle("Projeção de início de ano x resultado efetivo — 2000 a 2025",
                 color=TXT, fontsize=13, x=.012, ha="left")
    fig.text(.012, .015, "Cada ponto é um ano. A linha tracejada marca projeção = realizado.",
             color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, .03, 1, .95))
    fig.savefig(os.path.join(ASSETS, "projetado_vs_realizado.png")); plt.close(fig)

    # 4) erro por ano (inicio do ano)
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.6), dpi=170)
    for ax, nome in zip(axes.ravel(), ORDEM):
        cfg = IND[nome]; d = dispersao[nome]
        xs = [p["ano"] for p in d]; ys = [p["erro"] for p in d]
        cores = [cfg["cor"] if v >= 0 else "#ff7b72" for v in ys]
        ax.bar(xs, ys, color=cores, width=.72)
        ax.axhline(0, color=MUTED, lw=1)
        ax.set_title(nome, color=TXT, fontsize=12, loc="left", pad=8)
        ax.set_ylabel("projeção − realizado")
        ax.grid(alpha=.3, lw=.6, axis="y"); ax.set_axisbelow(True); ax.tick_params(labelsize=8)
        for s in ("top", "right"): ax.spines[s].set_visible(False)
    fig.suptitle("Erro da projeção de início de ano, ano a ano — 2000 a 2025",
                 color=TXT, fontsize=13, x=.012, ha="left")
    fig.text(.012, .015, "Barras na cor do indicador = projeção acima do realizado; vermelho = abaixo.",
             color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, .03, 1, .95))
    fig.savefig(os.path.join(ASSETS, "erro_por_ano.png")); plt.close(fig)

    # 5) 2026 em andamento
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.2), dpi=170)
    for ax, nome in zip(axes.ravel(), ORDEM):
        cfg = IND[nome]; e = evolucao[nome]
        datas = pd.to_datetime(e["datas"])
        ax.plot(datas, e["proj"], color=cfg["cor"], lw=1.9)
        if e.get("realizado_parcial") is not None:
            ax.axhline(e["realizado_parcial"], color=TXT, lw=1.1, ls=(0, (4, 3)))
            if e.get("realizado_completo"):
                rot = "fim do ano: %s" % fmt_num(e["realizado_parcial"], cfg["unidade"])
            elif nome == "IPCA":
                rot = "acumulado jan–nov: %s" % fmt_num(e["realizado_parcial"], cfg["unidade"])
            else:
                rot = "último dado: %s" % fmt_num(e["realizado_parcial"], cfg["unidade"])
            ax.annotate(rot.replace(".", ","), xy=(datas[0], e["realizado_parcial"]),
                        xytext=(2, 5), textcoords="offset points", ha="left",
                        color=MUTED, fontsize=7.5)
        ax.set_title(nome, color=TXT, fontsize=12, loc="left", pad=8)
        ax.set_ylabel("mediana Focus para 2026")
        ax.grid(alpha=.3, lw=.6); ax.set_axisbelow(True); ax.tick_params(labelsize=8)
        for s in ("top", "right"): ax.spines[s].set_visible(False)
    fig.suptitle("Como a projeção para 2026 evoluiu — pesquisas desde jan/2025",
                 color=TXT, fontsize=13, x=.012, ha="left")
    fig.text(.012, .015, "Fonte: BCB (Focus/Expectativas e SGS). Ano ainda não encerrado.",
             color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, .03, 1, .95))
    fig.savefig(os.path.join(ASSETS, "focus_2026.png")); plt.close(fig)

    # ------------------------------------------------------------ destaques (calculados)
    def br(v, casas=2):
        return ("%.*f" % (casas, v)).replace(".", ",")

    destaques = []
    for nome in ORDEM:
        s = resumo[nome]
        if s["mae_inicio"] is None:
            continue
        destaques.append({"indicador": nome, "anos": s["anos"], "mae_inicio": s["mae_inicio"],
                          "mae_3m": s["mae_3m"], "mae_vespera": s["mae_vespera"],
                          "anos_abaixo": s["anos_abaixo"], "anos_acima": s["anos_acima"],
                          "ano_maior_erro": s["ano_maior_erro"], "maior_erro": s["maior_erro"],
                          "unidade": s["unidade"]})

    # ------------------------------------------------------------ data.json
    payload = {
        "meta": {
            "titulo": "Focus em Números",
            "gerado_em": HOJE.isoformat(),
            "coletado_em": json.load(open(os.path.join(RAW, "meta.json"), encoding="utf-8"))["coletado_em"],
            "fonte": "Banco Central do Brasil — Focus/Expectativas de Mercado (API Olinda) e SGS",
            "url_focus": "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/ExpectativasMercadoAnuais",
            "url_sgs": "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados",
            "primeiro_ano": PRIMEIRO_ANO,
            "ultimo_ano_metricas": ANO_METRICAS_FINAL,
            "ano_em_andamento": ANO_EM_ANDAMENTO,
            "unidades": {"IPCA": "p.p.", "Selic": "p.p.", "Câmbio": "R$/US$", "PIB": "p.p."},
        },
        "resumo": resumo,
        "horizonte": horizonte,
        "dispersao": dispersao,
        "anual": {n: [l for l in ano_rows if l["indicador"] == n] for n in ORDEM},
        "evolucao2026": evolucao,
        "destaques": destaques,
        "cores": {n: IND[n]["cor"] for n in ORDEM},
    }
    with open(os.path.join(DOCS, "data.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))

    # ------------------------------------------------------------ console
    print("anos:", {n: resumo[n]["anos"] for n in ORDEM})
    for n in ORDEM:
        s = resumo[n]
        print("%-6s MAE inicio %.3f | meio %.3f | 3m %.3f | vespera %.3f | vies %.3f | maior %.3f (%s)" % (
            n, s["mae_inicio"], s["mae_meio"], s["mae_3m"], s["mae_vespera"], s["vies_inicio"],
            s["maior_erro"], s["ano_maior_erro"]))
    print("linhas projecoes:", len(proj), "| csvs em", PROC)
    print("2026:", {n: (evolucao[n].get("realizado_parcial"), evolucao[n]["proj"][-1]) for n in ORDEM})


if __name__ == "__main__":
    main()
