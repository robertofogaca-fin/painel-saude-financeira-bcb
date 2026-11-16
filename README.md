# Painel de Saúde Financeira das Instituições de Pagamento

[![testes](https://github.com/robertofogaca-fin/painel-saude-financeira-bcb/actions/workflows/testes.yml/badge.svg)](https://github.com/robertofogaca-fin/painel-saude-financeira-bcb/actions/workflows/testes.yml)
![Python](https://img.shields.io/badge/python-3.12+-111111)
![DuckDB](https://img.shields.io/badge/DuckDB-SQL-F56600)
![Streamlit](https://img.shields.io/badge/Streamlit-app-F56600)

**App publicado:** https://painel-ips-bcb.streamlit.app/

Solidez, rentabilidade e crescimento dos **conglomerados liderados por instituições de pagamento (IPs)** reguladas pelo Banco Central do Brasil, construído de ponta a ponta com **dados públicos do IF.data**: extração via API, modelagem em SQL e um app web interativo.

![Visão geral](docs/img/01_home.png)

## A pergunta de negócio

> Como estão a solidez, a rentabilidade e o crescimento das instituições de pagamento, e como elas se comparam entre si ao longo do tempo?

Na data-base 06/2026 o painel cobre **153 conglomerados** que somam **R$ 919 bilhões em ativos**, com 12 trimestres de histórico (09/2023 a 06/2026).

## Stack (100% gratuita)

| Camada | Ferramenta |
|---|---|
| Extração | Python, [`python-bcb`](https://github.com/wilsonfreitas/python-bcb), API OData do IF.data |
| Armazenamento | Parquet + DuckDB |
| Transformação | SQL (staging → universo → fatos → indicadores) |
| Visualização | Streamlit + Plotly |
| Qualidade | pytest com dados fictícios + GitHub Actions |

## Arquitetura

```
API IF.data (BCB)
   │  src/extract_ifdata.py   cadastro + relatórios Resumo, DRE e Capital (12 trimestres)
   ▼
data/raw/*.parquet
   │  src/load_duckdb.py      executa sql/01 → sql/04 e roda checagens de qualidade
   ▼
data/warehouse.duckdb  ──►  data/app/*.parquet  ──►  app/ (Streamlit)
```

## Decisões de modelagem

Estas escolhas são o coração do projeto: sem elas os números estariam errados.

1. **Universo: só IPs que lideram o próprio conglomerado prudencial.** IPs dentro de grupos bancários (ex.: adquirentes de grandes bancos) ficam de fora, porque o Índice de Basileia delas é o do banco. Regra: `SegmentoTb = 'Instituição de Pagamento'`, situação ativa e `CNPJ da IP = CNPJ líder do conglomerado`.
2. **Visão de conglomerado prudencial para todos os indicadores.** É a única visão em que o Índice de Basileia existe. Usar saldos individuais com Basileia do conglomerado misturaria perímetros diferentes.
3. **Lucro e despesas vêm acumulados no semestre.** Março e setembro trazem o trimestre; junho e dezembro, o semestre inteiro. O pipeline converte para trimestre (`jun − mar`, `dez − set`) antes de calcular os indicadores de 12 meses.
4. **COSIF 2.0 (2025).** Contas que mudaram de nome (ex.: *Carteira de Crédito Classificada* → *Carteira de Crédito*) são unificadas para manter a série comparável.
5. **Qualidade dos dados da fonte.** A API devolveu a data-base 09/2025 com todas as linhas triplicadas; a extração remove cópias exatas e falha se a mesma conta vier com saldos diferentes.
6. **Basileia acima de 100%.** Acontece em IPs com ativo ponderado pelo risco quase nulo. O número é verdadeiro, mas não comparável: fica marcado e o painel usa medianas.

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

python src/extract_ifdata.py        # baixa 12 trimestres do IF.data (~5 min)
python src/load_duckdb.py           # monta o DuckDB e exporta os dados do app
streamlit run app/Home.py           # abre o painel
pytest -v                           # testes
```

## Estrutura

```
├── app/                    # Streamlit: Home + páginas Comparativo, Ranking e Ficha
├── data/app/               # Parquet pequenos lidos pelo app (versionados)
├── notebooks/              # 01_exploracao_ifdata.ipynb (Fase 1)
├── sql/                    # 01_staging · 02_universo · 03_fatos · 04_indicadores
├── src/                    # config, extração e carga
└── tests/                  # testes do pipeline SQL com dados fictícios
```

## Próximos passos

- Expandir para todo o sistema financeiro (bancos, cooperativas, financeiras, corretoras), com comparativos por tipo (`Tcb`) e porte (`S1`–`S5`).
- Indicadores específicos de bancos: margem financeira e qualidade da carteira por nível de risco.

## Aviso

Painel educacional, construído com dados públicos do Banco Central do Brasil ([IF.data](https://www3.bcb.gov.br/ifdata/), licença ODbL). Não é recomendação de investimento nem avaliação de risco de nenhuma instituição.

---

**Roberto Fogaça** · Contabilidade, tributário e tesouraria em instituições reguladas pelo BCB · RF Analytics
