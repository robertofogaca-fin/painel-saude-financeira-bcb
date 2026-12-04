# Painel de Saúde Financeira das Instituições de Pagamento

[![testes](https://github.com/robertofogaca-fin/painel-saude-financeira-bcb/actions/workflows/testes.yml/badge.svg)](https://github.com/robertofogaca-fin/painel-saude-financeira-bcb/actions/workflows/testes.yml)
[![atualizar-dados](https://github.com/robertofogaca-fin/painel-saude-financeira-bcb/actions/workflows/atualizar-dados.yml/badge.svg)](https://github.com/robertofogaca-fin/painel-saude-financeira-bcb/actions/workflows/atualizar-dados.yml)
![Python](https://img.shields.io/badge/python-3.12+-111111)
![DuckDB](https://img.shields.io/badge/DuckDB-SQL-F56600)
![Streamlit](https://img.shields.io/badge/Streamlit-app-F56600)

**App publicado:** https://painel-ips-bcb.streamlit.app/

Solidez, rentabilidade e crescimento dos **conglomerados liderados por instituições de pagamento (IPs)** reguladas pelo Banco Central do Brasil, construído de ponta a ponta com **dados públicos do IF.data**: extração automatizada, modelagem em SQL e um app web interativo.

![Visão geral](docs/img/01_home.png)

## A pergunta de negócio

> Como estão a solidez, a rentabilidade e o crescimento das instituições de pagamento, e como elas se comparam entre si ao longo do tempo?

A série começa em 09/2023 e ganha um trimestre a cada nova publicação do IF.data, sem intervenção manual (veja [Atualização automática](#atualização-automática)).

## Stack (100% gratuita)

| Camada | Ferramenta |
|---|---|
| Extração | Python (biblioteca padrão), arquivos JSON do [site do IF.data](https://www3.bcb.gov.br/ifdata/) |
| Armazenamento | Parquet + DuckDB |
| Transformação | SQL (staging → universo → fatos → indicadores) |
| Visualização | Streamlit + Plotly |
| Qualidade | pytest com dados fictícios + GitHub Actions |
| Atualização | GitHub Actions agendado (semanal) |

## Arquitetura

```
Site do IF.data (BCB) + data/historico/
   │  src/extract_ifdata.py   cadastro + Resumo, DRE, Capital, Ativo e Passivo (desde 09/2023)
   ▼
data/raw/*.parquet
   │  src/load_duckdb.py      executa sql/01 → sql/04 e roda checagens de qualidade
   ▼
data/warehouse.duckdb  ──►  data/app/*.parquet  ──►  app/ (Streamlit)
```

## Atualização automática

O workflow [`atualizar-dados`](.github/workflows/atualizar-dados.yml) roda às segundas e quintas (a quinta é uma segunda chance se o site do BCB estiver fora do ar) e também pode ser disparado à mão em **Actions → atualizar-dados → Run workflow**:

1. roda os testes;
2. baixa do IF.data as datas-base novas e baixa de novo as 5 mais recentes, porque em dezembro o BCB republica os 4 trimestres anteriores;
3. recalcula os indicadores no DuckDB;
4. aplica as travas de qualidade (decisão 8): se a publicação do BCB estiver incompleta, o workflow para sem tocar no app;
5. se algum dado mudou (comparação por conteúdo, não por arquivo), gera o relatório em PDF e faz commit de `data/app/` e `relatorios/`; o Streamlit Cloud republica o app;
6. deixa a página do site (`painel.html`) para baixar nos artefatos da execução;
7. se for uma **data-base nova** (e não só uma revisão), abre uma issue no repositório com os destaques do trimestre e uma lista do que falta fazer (conferir o relatório, atualizar o site, post).

Os Parquet brutos não vão para o Git: ficam no cache do GitHub Actions entre uma execução e outra.

## Relatório trimestral

A cada data-base, [`src/gerar_relatorio.py`](src/gerar_relatorio.py) monta um panorama do segmento em PDF, em [`relatorios/`](relatorios/): indicadores com variação no trimestre e em 12 meses, destaques escritos a partir dos números, gráficos, as 10 maiores instituições, os maiores crescimentos e quem entrou ou saiu da lista de prejuízo. Nenhum texto é escrito à mão: tudo muda sozinho com os dados.

## Decisões de modelagem

Estas escolhas são o coração do projeto: sem elas os números estariam errados.

1. **Universo: só IPs que lideram o próprio conglomerado prudencial.** IPs dentro de grupos bancários (ex.: adquirentes de grandes bancos) ficam de fora, porque o Índice de Basileia delas é o do banco. Regra: `SegmentoTb = 'Instituição de Pagamento'`, situação ativa e `CNPJ da IP = CNPJ líder do conglomerado`.
2. **Visão de conglomerado prudencial para todos os indicadores.** É a única visão em que o Índice de Basileia existe. Usar saldos individuais com Basileia do conglomerado misturaria perímetros diferentes.
3. **Lucro e despesas vêm acumulados no semestre.** Março e setembro trazem o trimestre; junho e dezembro, o semestre inteiro. O pipeline converte para trimestre (`jun − mar`, `dez − set`) antes de calcular os indicadores de 12 meses.
4. **COSIF 2.0 (2025).** Contas que mudaram de nome (ex.: *Carteira de Crédito Classificada* → *Carteira de Crédito*) são unificadas para manter a série comparável.
5. **Qualidade dos dados da fonte.** A API devolveu a data-base 09/2025 com todas as linhas triplicadas; o staging remove as cópias exatas. Os servidores do BCB também ficam fora do ar com frequência, por isso a extração repete cada chamada até 5 vezes, esperando de 30 segundos a 2 minutos entre elas.
6. **Basileia acima de 100%.** Acontece em IPs com ativo ponderado pelo risco quase nulo. O número é verdadeiro, mas não comparável: fica marcado e o painel usa medianas.
7. **Mudança no cadastro do IF.data (dez/2026).** A API deixou de devolver as linhas dos conglomerados (`Td = 'C'`). A regra do universo passou a usar só a linha da própria IP, e o nome do conglomerado vem de [`data/ref/conglomerados_prudenciais.csv`](data/ref/conglomerados_prudenciais.csv). O resultado é idêntico ao anterior nos trimestres já publicados.
8. **Fonte: do OData para os arquivos do site (dez/2026).** A API Olinda (OData) do IF.data passou a devolver erro 500 em nov/2026. A extração agora lê os mesmos arquivos JSON que a página oficial do IF.data usa e os converte para o formato da API ([`src/fonte_site.py`](src/fonte_site.py)), então o SQL não mudou. Conferido em 06/2026: contas, nomes de colunas e saldos idênticos. O catálogo do site começa em 03/2025; as datas de 09/2023 a 12/2024 vêm de [`data/historico/`](data/historico/LEIA-ME.md), com o que a API entregou quando funcionava. O site não informa qual IP lidera cada conglomerado: vale o líder já conhecido, senão a única IP do conglomerado, senão a maior.
9. **Trava antes de publicar.** A carga para com erro, sem mexer em `data/app/`, se a data-base nova vier com menos de 90% dos conglomerados da anterior, sem Índice de Basileia, ou se o app fosse perder alguma data-base que já mostra.

## Indicadores

| Indicador | Fórmula |
|---|---|
| Índice de Basileia | PR / RWA (informado pelo BCB) |
| PL / Ativo | Patrimônio líquido / Ativo total |
| ROE 12 meses | Lucro dos 4 últimos trimestres / média do PL (atual e 12 meses antes) |
| ROA 12 meses | Lucro dos 4 últimos trimestres / média do Ativo |
| Custo operacional / Ativo | (Despesas de pessoal + administrativas, 12m) / Ativo médio |
| Crescimento 12m | Ativo e carteira de crédito contra a mesma data do ano anterior |
| Alertas | PL negativo · Basileia em queda por 3 trimestres · prejuízo em 12 meses |
| Saldo de contas pré-pagas | Saldo em conta de pagamento pré-paga (COSIF 4193000009) e sua participação no passivo exigível; a partir de 03/2025 |

**Sobre o saldo de contas pré-pagas:** pela Resolução BCB 80/2021, o saldo das contas de pagamento precisa estar aplicado em títulos públicos federais ou depositado no Banco Central. O painel mostra o saldo, mas **não calcula essa cobertura**: o relatório de Ativo do IF.data não separa os títulos públicos dos demais títulos, e os recursos no BCB ficam misturados em "Outros Ativos Realizáveis". Uma aproximação daria resultados enganosos. A medida exata exige os balancetes COSIF.

## O que o app oferece

- **Home:** números do segmento, evolução das medianas, 10 maiores, concentração, saldo de contas pré-pagas, evolução dos alertas ao longo do tempo e quem entrou ou saiu da lista de prejuízo em 12 meses.
- **Comparativo:** até 5 instituições contra a mediana do segmento.
- **Ranking:** ordena por qualquer indicador, com filtro de porte.
- **Ficha da instituição:** histórico completo e alertas.
- **Em todas as páginas:** definição do indicador escolhido, glossário, download em CSV (no formato do Excel em português) e a data da última atualização no rodapé.

## Telas

| Comparativo | Ranking | Ficha da instituição |
|---|---|---|
| ![](docs/img/02_comparativo.png) | ![](docs/img/03_ranking.png) | ![](docs/img/04_ficha.png) |

## Como rodar

```bash
git clone https://github.com/robertofogaca-fin/painel-saude-financeira-bcb.git
cd painel-saude-financeira-bcb
python -m venv .venv
.venv\Scripts\Activate.ps1          # Windows  (Linux/Mac: source .venv/bin/activate)
pip install -r requirements.txt

python src/extract_ifdata.py        # baixa as datas-base desde 09/2023 (~5 min na primeira vez)
python src/load_duckdb.py           # monta o DuckDB e exporta os dados do app
streamlit run app/Home.py           # abre o painel
python src/gerar_relatorio.py       # relatório trimestral em PDF (relatorios/)
python src/gerar_pagina_site.py     # versão estática para o site (site/painel.html)
pytest -v                           # testes
```

## Estrutura

```
├── app/                    # Streamlit: Home + páginas Comparativo, Ranking e Ficha
├── data/app/               # Parquet pequenos lidos pelo app (versionados)
├── data/historico/         # datas-base de 09/2023 a 12/2024 (API Olinda), filtradas às IPs
├── data/ref/               # nome e líder conhecido de cada conglomerado prudencial
├── notebooks/              # 01_exploracao_ifdata.ipynb (Fase 1)
├── relatorios/             # panorama trimestral em PDF, um por data-base
├── sql/                    # 01_staging · 02_universo · 03_fatos · 04_indicadores
├── src/                    # config, extração, carga, relatório e página do site
└── tests/                  # testes do pipeline SQL com dados fictícios
```

## Próximos passos

- Expandir para todo o sistema financeiro (bancos, cooperativas, financeiras, corretoras), com comparativos por tipo (`Tcb`) e porte (`S1`–`S5`).
- Indicadores específicos de bancos: margem financeira e qualidade da carteira por nível de risco.

## Aviso

Painel educacional, construído com dados públicos do Banco Central do Brasil ([IF.data](https://www3.bcb.gov.br/ifdata/), licença ODbL). Não é recomendação de investimento nem avaliação de risco de nenhuma instituição.

---

**Roberto Fogaça** · Contabilidade, tributário e tesouraria em instituições reguladas pelo BCB · RF Analytics
