# Focus em Números

As projeções do mercado acertam? O projeto compara a mediana das expectativas do **Boletim Focus** (Banco Central do Brasil) para IPCA, Selic, câmbio e PIB com o resultado efetivo de cada ano, de 2000 a 2025, e mede o erro e o viés por horizonte de projeção.

**Dashboard:** https://pablopietro-data.github.io/focus-em-numeros/

## O que o painel mostra

- Erro absoluto médio e viés do Focus para cada indicador, de 12 meses antes do fim do ano até a última pesquisa de dezembro.
- Projeção de início de ano contra o resultado efetivo, ano a ano.
- Distribuição do erro por ano, para não esconder anos atípicos atrás de uma média.
- Como a projeção para 2026 evoluiu desde janeiro de 2025, com o último dado disponível de cada indicador.

## Resultado em uma tabela

Projeção de início de ano = última pesquisa de janeiro. Três meses antes = última pesquisa até 30/09. Erro = projeção − realizado. Viés = média do erro com sinal.

| Indicador | Erro absoluto médio (início do ano) | Erro absoluto médio (3 meses antes) | Viés médio (início do ano) | Maior erro absoluto (ano) | Anos com projeção abaixo do realizado |
|---|---|---|---|---|---|
| IPCA | 1,58 p.p. | 0,75 p.p. | −0,80 p.p. | 7,73 p.p. (2002) | 16 de 26 |
| Selic | 2,29 p.p. | 0,53 p.p. | −0,59 p.p. | 8,00 p.p. (2002) | 11 de 26 |
| Câmbio | R$ 0,50 | R$ 0,18 | −R$ 0,08 | R$ 1,27 (2024) | 14 de 26 |
| PIB | 1,55 p.p. | 0,53 p.p. | +0,07 p.p. | 5,58 p.p. (2020) | 13 de 26 |

Amostra: 26 anos (2000 a 2025). O ano de 2026 não entra nas métricas porque ainda não fechou.

## Fontes

Todos os números vêm de dados abertos do Banco Central, sem ajuste manual:

- **Focus / Expectativas de Mercado** — API Olinda, série `ExpectativasMercadoAnuais`, mediana dos respondentes por ano de referência: <https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/ExpectativasMercadoAnuais>
- **SGS 433** — IPCA, variação mensal (%): <https://api.bcb.gov.br/dados/serie/bcdata.sgs.433/dados?formato=json>
- **SGS 432** — Taxa Selic meta diária (% a.a.): <https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados?formato=json>
- **SGS 1** — Taxa de câmbio livre, dólar americano (venda), diária: <https://api.bcb.gov.br/dados/serie/bcdata.sgs.1/dados?formato=json>
- **SGS 7326** — PIB, taxa de variação real anual (%): <https://api.bcb.gov.br/dados/serie/bcdata.sgs.7326/dados?formato=json>

As respostas brutas estão versionadas em `data/raw/`, com a URL exata e a data da coleta.

## Método

- **Projeção:** mediana do Focus para o ano de referência na data da pesquisa.
- **Realizado:** IPCA pela composição das variações mensais; Selic pelo último valor do ano da meta; câmbio pelo último valor do ano do dólar comercial de venda; PIB pela taxa anual publicada (IBGE).
- **Horizonte:** meses entre a data da pesquisa e 31/12 do ano de referência, arredondados. As métricas usam pesquisas feitas a partir de janeiro do ano anterior.
- **Erro:** projeção − realizado. **MAE:** média do erro absoluto. **RMSE:** raiz da média dos erros ao quadrado. **Viés:** média do erro com sinal.
- **2026:** fora das métricas. O IPCA vai até novembro, câmbio e Selic usam o último dado disponível e o PIB do ano ainda não foi divulgado.

## Limitações

- O Focus é a mediana de expectativas de instituições financeiras, não uma previsão oficial do Banco Central.
- O PIB realizado é o valor publicado na série do BCB na data da coleta, sujeito a revisões do IBGE; anos antigos carregam a revisão mais recente.
- A mediana pode mudar ao longo do dia da pesquisa; usa-se a última pesquisa disponível até a data de corte.
- A média é sensível a anos de erro grande; por isso o painel mostra também a mediana do erro absoluto e o erro ano a ano.

## Gráficos

![Erro absoluto médio por horizonte](assets/erro_por_horizonte.png)
![Viés por horizonte](assets/vies_por_horizonte.png)
![Projetado x realizado](assets/projetado_vs_realizado.png)
![Erro por ano](assets/erro_por_ano.png)
![Projeção para 2026 ao longo do tempo](assets/focus_2026.png)

## Estrutura

```
.
├── index.html                  # dashboard (GitHub Pages)
├── assets/                     # gráficos em PNG e Chart.js local
├── data/
│   ├── raw/                    # respostas cruas das APIs do BCB + meta.json
│   └── processado/             # projeções, realizado, erro por ano, métricas
├── docs/data.json              # dados que alimentam o dashboard
└── src/
    ├── fetch.py                # baixa Focus e SGS
    ├── analysis.py             # calcula métricas, CSV e gráficos
    └── build_dashboard.py      # injeta os dados no template do dashboard
```

## Como reproduzir

```bash
python3 src/fetch.py            # baixa os dados brutos do BCB
python3 src/analysis.py         # gera CSV, gráficos e docs/data.json
python3 src/build_dashboard.py  # gera o index.html
```

Requisitos: Python 3 com `pandas`, `numpy` e `matplotlib`. O dashboard usa Chart.js, incluído em `assets/`.

Os números do dashboard têm que bater com os CSV gerados pelo script. Se não baterem, o problema está no código, não nos dados.

## Autor

Pablo Pietro — analista de dados. [github.com/pablopietro-data](https://github.com/pablopietro-data)

## Checagem visual antes de publicar

Dashboard quebrado no celular passa despercebido: rótulo de eixo amontoado, tabela que estoura a tela, texto cortado. O repositório tem um validador que renderiza o `index.html` no Chrome em várias larguras e falha quando encontra esse tipo de erro.

```bash
python3 tools/visual_check.py
python3 tools/visual_check.py --widths 360,390,768,1280,1440 --screenshots out/visual
python3 tools/visual_check.py --url https://pablopietro-data.github.io/focus-em-numeros/
```

Ele acusa rolagem lateral, elemento vazando da viewport, texto cortado, rótulo de eixo sobreposto ou maior que a área do gráfico, canvas estreito demais e texto abaixo de 10 px. Sai com código 1 quando encontra erro, então serve de portão em pipeline, e roda no GitHub Actions a cada push (`.github/workflows/visual-check.yml`).

---

