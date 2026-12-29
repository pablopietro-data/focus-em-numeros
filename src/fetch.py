#!/usr/bin/env python3
"""Baixa os dados abertos do Banco Central usados no projeto.

Fontes (todas públicas, sem chave):
  * Focus / Expectativas de Mercado (API Olinda, conjunto Expectativas):
    ExpectativasMercadoAnuais -- mediana das projeções anuais para IPCA,
    PIB Total, Cambio e Selic.
  * SGS (Sistema Gerenciador de Series Temporais):
    433  IPCA - variacao mensal (%)
    432  Taxa Selic meta diaria (% a.a.)
    1    Taxa de cambio livre - dolar americano (venda), diaria (R$/US$)
    7326 PIB - taxa de variacao real anual (%)

Cada resposta e gravada crua em data/raw/, com a URL exata, a data da coleta
e a unidade. Rodar de novo sobrescreve os arquivos.
"""
import json, os, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(BASE, "data", "raw")
UA = {"User-Agent": "focus-em-numeros/1.0 (projeto de dados; contato via GitHub)"}

FOCUS_URL = ("https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/"
             "ExpectativasMercadoAnuais")
INDICADORES = {
    "IPCA": "ipca",
    "PIB Total": "pib",
    "Cambio": "cambio",
    "Selic": "selic",
}
# a API grafa "Câmbio" com acento no filtro OData
INDICADOR_API = {"IPCA": "IPCA", "PIB Total": "PIB Total", "Cambio": "C\u00e2mbio", "Selic": "Selic"}

SGS = {
    433: ("ipca_mensal", "IPCA - variacao mensal (%)"),
    432: ("selic_meta", "Taxa Selic meta diaria (% a.a.)"),
    1: ("cambio_dolar", "Taxa de cambio livre - dolar americano (venda) - diaria (R$/US$)"),
    7326: ("pib_anual", "PIB - taxa de variacao real anual (%)"),
}


def get_json(url, tentativas=4):
    for i in range(tentativas):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            if i == tentativas - 1:
                raise
            print("  retry", i + 1, e, file=sys.stderr)
            time.sleep(2 * (i + 1))


def fetch_focus(indicador):
    api = INDICADOR_API[indicador]
    flt = "Indicador eq '%s' and DataReferencia le '2026' and Data ge '2000-01-01'" % api
    select = "Data,DataReferencia,Mediana,Media,Minimo,Maximo,numeroRespondentes,baseCalculo"
    rows, skip, page = [], 0, 50000
    while True:
        # OData do BCB nao aceita "+" como espaco: precisa ser %20
        q = "&".join("%s=%s" % (urllib.parse.quote(k, safe=""), urllib.parse.quote(str(v), safe=""))
                     for k, v in (("$filter", flt), ("$select", select), ("$orderby", "Data asc"),
                                  ("$top", page), ("$skip", skip), ("$format", "json")))
        url = FOCUS_URL + "?" + q
        data = get_json(url)
        batch = data.get("value", [])
        rows.extend(batch)
        print("  %s: +%d (skip %d)" % (indicador, len(batch), skip))
        if len(batch) < page:
            break
        skip += page
    return rows, url


def main():
    os.makedirs(RAW, exist_ok=True)
    coletado = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    meta = {"coletado_em": coletado, "fontes": []}

    for indicador, slug in INDICADORES.items():
        print("Focus", indicador)
        rows, url = fetch_focus(indicador)
        path = os.path.join(RAW, "focus_%s.json" % slug)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"url": url, "coletado_em": coletado, "indicador": indicador,
                       "unidade": "pontos percentuais (IPCA, PIB, Selic) ou R$/US$ (cambio)",
                       "linhas": len(rows), "value": rows}, f, ensure_ascii=False)
        meta["fontes"].append({"arquivo": "data/raw/focus_%s.json" % slug, "url": url,
                               "linhas": len(rows), "indicador": indicador})
        print("  ->", len(rows), "linhas")

    for codigo, (slug, unidade) in SGS.items():
        print("SGS", codigo, slug)
        # series diarias: a API so aceita janelas de no maximo 10 anos
        if codigo in (432, 1):
            rows, urls = [], []
            for ano_ini in (1999, 2009, 2019):
                ano_fim = ano_ini + 9
                url = ("https://api.bcb.gov.br/dados/serie/bcdata.sgs.%d/dados?formato=json"
                       "&dataInicial=01/01/%d&dataFinal=31/12/%d" % (codigo, ano_ini, ano_fim))
                rows.extend(get_json(url))
                urls.append(url)
            url = " | ".join(urls)
        else:
            url = ("https://api.bcb.gov.br/dados/serie/bcdata.sgs.%d/dados?formato=json"
                   "&dataInicial=01/01/1999" % codigo)
            rows = get_json(url)
        path = os.path.join(RAW, "sgs_%d_%s.json" % (codigo, slug))
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"url": url, "coletado_em": coletado, "codigo_sgs": codigo,
                       "unidade": unidade, "linhas": len(rows), "value": rows},
                      f, ensure_ascii=False)
        meta["fontes"].append({"arquivo": "data/raw/sgs_%d_%s.json" % (codigo, slug),
                               "url": url, "linhas": len(rows), "unidade": unidade})
        print("  ->", len(rows), "linhas")

    with open(os.path.join(RAW, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print("ok", coletado)


if __name__ == "__main__":
    main()
