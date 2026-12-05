"""Funções compartilhadas pelas páginas do app: leitura dos dados e formatação."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

APP_DATA = Path(__file__).resolve().parents[1] / "data" / "app"

# Identidade visual RF Analytics
LARANJA = "#F56600"
PRETO = "#111111"
CINZA = "#8C8C8C"
CINZA_CLARO = "#D9D9D9"
PALETA = [LARANJA, PRETO, "#5B5B5B", "#F5A05B", "#A6A6A6"]
FONTE = "Arial"

FONTE_DADOS = ("Fonte: Banco Central do Brasil, IF.data e balancetes COSIF (dados abertos, licença ODbL). "
               "Visão de conglomerado prudencial liderado por instituição de pagamento.")
AVISO = ("Painel educacional, com dados públicos. Não é recomendação de investimento "
         "nem avaliação de risco de nenhuma instituição.")

# Indicadores disponíveis: coluna -> (rótulo, formato, maior_é_melhor)
INDICADORES = {
    "indice_basileia":                    ("Índice de Basileia", "pct", True),
    "indice_capital_principal":           ("Índice de Capital Principal", "pct", True),
    "razao_alavancagem":                  ("Razão de Alavancagem", "pct", True),
    "pl_sobre_ativo":                     ("PL / Ativo", "pct", True),
    "roe_12m":                            ("ROE 12 meses", "pct", True),
    "roa_12m":                            ("ROA 12 meses", "pct", True),
    "custo_operacional_sobre_ativo_12m":  ("Custo operacional / Ativo (12m)", "pct", False),
    "cresc_ativo_12m":                    ("Crescimento do ativo (12m)", "pct", True),
    "cresc_carteira_12m":                 ("Crescimento da carteira de crédito (12m)", "pct", True),
    "ativo_total":                        ("Ativo total", "brl", True),
    "patrimonio_liquido":                 ("Patrimônio líquido", "brl", True),
    "carteira_credito":                   ("Carteira de crédito", "brl", True),
    "lucro_12m":                          ("Lucro líquido 12 meses", "brl", True),
    "conta_pagamento_prepaga":            ("Saldo em contas pré-pagas (clientes)", "brl", True),
    "conta_pagamento_sobre_passivo":      ("Contas pré-pagas / Passivo exigível", "pct", True),
    "cresc_conta_pagamento_12m":          ("Crescimento das contas pré-pagas (12m)", "pct", True),
    "cobertura_min":                      ("Cobertura do saldo pré-pago (mínima)", "pct", True),
    "cobertura_max":                      ("Cobertura do saldo pré-pago (máxima)", "pct", True),
}


# O que cada indicador mede e como é calculado (aparece abaixo dos seletores)
GLOSSARIO = {
    "indice_basileia": "Patrimônio de Referência dividido pelos ativos ponderados pelo risco (RWA), "
                       "informado pelo BCB. Mede quanto capital a instituição tem para cada real de risco. "
                       "Acima de 100% indica RWA muito pequeno e não é comparável.",
    "indice_capital_principal": "Capital Principal (a parte de maior qualidade do capital, basicamente o PL "
                                "menos ajustes prudenciais) dividido pelo RWA.",
    "razao_alavancagem": "Capital Nível I dividido pela exposição total, sem ponderação pelo risco. "
                         "Complementa o Basileia: mostra o tamanho do balanço frente ao capital.",
    "pl_sobre_ativo": "Patrimônio líquido dividido pelo ativo total. Quanto do balanço é financiado "
                      "com capital próprio.",
    "roe_12m": "Lucro líquido dos 4 últimos trimestres dividido pela média do PL "
               "(data-base atual e 12 meses antes).",
    "roa_12m": "Lucro líquido dos 4 últimos trimestres dividido pela média do ativo total.",
    "custo_operacional_sobre_ativo_12m": "Despesas de pessoal e administrativas dos 4 últimos trimestres "
                                         "divididas pelo ativo médio. Quanto menor, mais eficiente.",
    "cresc_ativo_12m": "Variação do ativo total contra a mesma data-base do ano anterior.",
    "cresc_carteira_12m": "Variação da carteira de crédito contra a mesma data-base do ano anterior.",
    "ativo_total": "Total de ativos do conglomerado prudencial.",
    "patrimonio_liquido": "Patrimônio líquido do conglomerado prudencial.",
    "carteira_credito": "Carteira de crédito classificada (operações com risco de crédito).",
    "conta_pagamento_prepaga": "Saldo que os clientes mantêm em contas de pagamento pré-pagas "
                               "(COSIF 4193000009, relatório Passivo). Disponível a partir de 03/2025.",
    "conta_pagamento_sobre_passivo": "Saldo das contas pré-pagas dividido pelo passivo exigível: "
                                     "quanto do que a IP deve está em contas pré-pagas.",
    "cresc_conta_pagamento_12m": "Variação do saldo em contas pré-pagas contra a mesma data-base do ano "
                                 "anterior. Disponível a partir de 03/2026.",
    "cobertura_min": "Recursos nas contas específicas da Res. BCB 80/2021 (depósito de moeda eletrônica "
                     "no BCB, COSIF 1.4.2.02.00, e títulos vinculados a saldos em conta pré-paga, "
                     "1.3.6.25.00) divididos pelo saldo em conta pré-paga, no balancete COSIF da IP líder.",
    "cobertura_max": "Soma à cobertura mínima a Conta PI no BCB (1.4.2.06.00) e as compromissadas "
                     "(1.2.1.10.00), que a norma também admite, mas que o balancete não separa do "
                     "restante da liquidez da IP. Pode passar muito de 100% em IPs com Pix de alto volume.",
    "lucro_12m": "Soma do lucro líquido dos 4 últimos trimestres. O IF.data publica o lucro acumulado "
                 "no semestre; o painel converte para trimestre antes de somar.",
}


@st.cache_data
def carregar_meta() -> dict:
    """Metadados da última atualização (gravados por src/load_duckdb.py)."""
    arq = APP_DATA / "metadata.json"
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}


def csv_excel(df: pd.DataFrame) -> bytes:
    """CSV que abre direto no Excel em português: ponto e vírgula e vírgula decimal."""
    return df.to_csv(index=False, sep=";", decimal=",", encoding="utf-8-sig").encode("utf-8-sig")


def tabela_numerica(df: pd.DataFrame, colunas: list[str]) -> pd.DataFrame:
    """Recorte com valores numéricos (sem formatação) e cabeçalhos legíveis, para download."""
    out = df[colunas].copy()
    if "anomes" in out:
        out["anomes"] = out["anomes"].map(rotulo_data)
    nomes = {c: INDICADORES[c][0] for c in colunas if c in INDICADORES}
    nomes |= {"anomes": "Data-base", "nome": "Instituição", "cnpj_ip_lider": "CNPJ da IP líder",
              "segmento_prudencial": "Segmento", "Posição": "Posição"}
    return out.rename(columns=nomes)


@st.cache_data
def carregar() -> tuple[pd.DataFrame, pd.DataFrame]:
    ind = pd.read_parquet(APP_DATA / "mart_indicadores.parquet")
    seg = pd.read_parquet(APP_DATA / "mart_segmento.parquet")
    ind["nome"] = (ind["nome_conglomerado"]
                   .str.replace(r"\s*-\s*PRUDENCIAL$", "", regex=True)
                   .str.replace(r"\s+IP$", "", regex=True)
                   .str.strip())
    ind["data_base"] = pd.to_datetime(ind["data_base"])
    for col in ("alerta_basileia_3_quedas", "alerta_pl_negativo", "alerta_prejuizo_12m",
                "basileia_nao_comparavel"):
        ind[col] = ind[col].astype("boolean").fillna(False).astype(bool)
    seg["data_base"] = pd.to_datetime(seg["data_base"])
    return ind, seg


# Grupos da visão de todo o sistema, na ordem em que aparecem (sql/02_universo.sql)
GRUPOS = ["Todo o sistema", "Bancos", "Cooperativas", "Instituições de pagamento", "SCDs e SEPs",
          "Financeiras", "Corretoras e distribuidoras", "Outras"]
# indicadores que só existem para as IPs (não entram na visão de todo o sistema)
SO_IPS = {"conta_pagamento_prepaga", "conta_pagamento_sobre_passivo", "cresc_conta_pagamento_12m",
          "cobertura_min", "cobertura_max"}


def _nome_curto(s: pd.Series) -> pd.Series:
    return (s.str.replace(r"\s*-\s*PRUDENCIAL$", "", regex=True)
             .str.replace(r"\s+IP$", "", regex=True).str.strip())


@st.cache_data
def carregar_sistema() -> tuple[pd.DataFrame, pd.DataFrame] | None:
    """Todo o sistema (mart_sistema) e o comparativo por grupo (mart_grupo).
    None enquanto esses arquivos ainda não foram gerados pelo src/load_duckdb.py."""
    arq_s, arq_g = APP_DATA / "mart_sistema.parquet", APP_DATA / "mart_grupo.parquet"
    if not (arq_s.exists() and arq_g.exists()):
        return None
    sis, grp = pd.read_parquet(arq_s), pd.read_parquet(arq_g)
    sis["nome"] = _nome_curto(sis["nome_conglomerado"])
    for df in (sis, grp):
        df["data_base"] = pd.to_datetime(df["data_base"])
    for col in ("alerta_basileia_3_quedas", "alerta_pl_negativo", "alerta_prejuizo_12m",
                "basileia_nao_comparavel"):
        sis[col] = sis[col].astype("boolean").fillna(False).astype(bool)
    return sis, grp


def rotulo_data(anomes: int) -> str:
    return f"{anomes % 100:02d}/{anomes // 100}"


def fmt_pct(v, casas: int = 1) -> str:
    if pd.isna(v):
        return "–"
    return f"{v * 100:,.{casas}f}%".replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_brl(v) -> str:
    if pd.isna(v):
        return "–"
    for divisor, sufixo in ((1e9, "bi"), (1e6, "mi"), (1e3, "mil")):
        if abs(v) >= divisor:
            txt = f"{v / divisor:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")
            return f"R$ {txt} {sufixo}"
    return f"R$ {v:,.0f}".replace(",", ".")


def fmt(v, tipo: str) -> str:
    return fmt_pct(v) if tipo == "pct" else fmt_brl(v)


def estilo_grafico(fig, altura: int = 380):
    fig.update_layout(
        height=altura,
        font=dict(family=FONTE, color=PRETO),
        plot_bgcolor="white",
        paper_bgcolor="white",
        margin=dict(l=10, r=10, t=40, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        separators=",.",
    )
    fig.update_xaxes(showgrid=False, linecolor=CINZA_CLARO)
    fig.update_yaxes(gridcolor="#EEEEEE", zeroline=False)
    return fig


def rodape() -> None:
    st.divider()
    meta = carregar_meta()
    if meta:
        atualizado = pd.to_datetime(meta["atualizado_em"]).strftime("%d/%m/%Y")
        st.caption(f"Dados até a data-base {rotulo_data(meta['ultima_data_base'])} · "
                   f"atualizados em {atualizado}. O painel busca novas publicações "
                   "do IF.data toda semana.")
    st.caption(FONTE_DADOS)
    st.caption(AVISO)
    st.caption("Desenvolvido por Roberto Fogaça · RF Analytics")
