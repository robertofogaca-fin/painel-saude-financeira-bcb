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


@st.cache_data
def carregar_entidades() -> pd.DataFrame | None:
    """Empresas com balanço e DRE resumidos, nas duas visões (mart_entidades)."""
    arq = APP_DATA / "mart_entidades.parquet"
    if not arq.exists():
        return None
    ent = pd.read_parquet(arq)
    ent["nome"] = _nome_curto(ent["nome"].fillna(ent["cod"]))
    ent["rotulo"] = ent["nome"] + " · " + ent["visao"].str.lower()
    repetido = ent.duplicated(["anomes", "rotulo"], keep=False)   # nomes iguais: mostra o código
    ent.loc[repetido, "rotulo"] = ent["rotulo"] + " (" + ent["cod"] + ")"
    return ent


@st.cache_data
def carregar_demonstrativos(codigos: tuple[str, ...]) -> pd.DataFrame:
    """Balanço e DRE resumidos só das empresas pedidas: lê do Parquet apenas essas linhas,
    para o app continuar leve com todas as empresas do sistema disponíveis."""
    arq = APP_DATA / "mart_demonstrativos.parquet"
    if not codigos or not arq.exists():
        return pd.DataFrame()
    return pd.read_parquet(arq, filters=[("cod", "in", list(codigos))])


@st.cache_data
def carregar_ip_individual() -> pd.DataFrame | None:
    """IPs na visão individual (mart_ip_individual)."""
    arq = APP_DATA / "mart_ip_individual.parquet"
    if not arq.exists():
        return None
    ip = pd.read_parquet(arq)
    ip["data_base"] = pd.to_datetime(ip["data_base"])
    ip["nome_conglomerado"] = _nome_curto(ip["nome_conglomerado"].fillna("–"))
    return ip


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


def _num(v: float, casas: int = 1) -> str:
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


CRESC_12M = {"ativo_total": "cresc_ativo_12m",
             "conta_pagamento_prepaga": "cresc_conta_pagamento_12m"}


def nome_curto_ip(s: pd.Series) -> pd.Series:
    """Razão social da IP sem o tipo e a forma jurídica, para gráficos e rankings:
    "PICPAY INSTITUIÇÃO DE PAGAMENTO S.A." -> "PICPAY"."""
    curto = (s.str.replace(r"(?i)\s*-?\s*INSTITUI[ÇC][ÃA]O DE PAGAMENTOS?\b", "", regex=True)
              .str.replace(r"(?i)\b(S\.?/?A\.?|LTDA\.?|EIRELI)(?=\s|$)", "", regex=True)
              .str.replace(r"\s*-\s*$", "", regex=True)
              .str.replace(r"\s{2,}", " ", regex=True).str.strip(" .-"))
    return curto.where(curto.str.len() > 0, s)


def ranking_html(d: pd.DataFrame, valor: str = "ativo_total", n: int = 10, divisor: float = 1e9,
                 rotulo_resto: str = "Outras") -> str:
    """Ranking das n maiores: posição, nome, barra proporcional, valor, % do total de d (o
    segmento inteiro, e não só das n maiores), % acumulado e crescimento em 12 meses. A líder
    fica em laranja; uma última linha reúne as demais. O acumulado mostra a concentração sem
    precisar de outro gráfico."""
    d = d.dropna(subset=[valor]).sort_values(valor, ascending=False)
    total, top = d[valor].sum(), d.head(n)
    if not len(top) or total <= 0:
        return ""
    col_cresc = CRESC_12M.get(valor)
    com_cresc = col_cresc in top
    cresc = top[col_cresc] if com_cresc else pd.Series([None] * len(top), index=top.index)
    maior = top[valor].iloc[0]
    grade = ("display:grid;grid-template-columns:26px minmax(0,1.3fr) minmax(0,1fr) 64px 44px "
             f"48px{' 58px' if com_cresc else ''};align-items:center;gap:8px;padding:6px 0;"
             "border-bottom:1px solid rgba(128,128,128,.25)")
    discreto = "text-align:right;opacity:.7;font-size:13px;font-variant-numeric:tabular-nums"
    html = ['<div translate="no" class="notranslate" style="font-family:Arial,sans-serif;font-size:14px">',
            f'<div style="{grade};font-size:12px;opacity:.7;border-bottom-color:rgba(128,128,128,.5)">'
            '<span></span><span>Instituição</span><span></span><span style="text-align:right">Valor</span>'
            '<span style="text-align:right">% seg.</span><span style="text-align:right">Acum.</span>'
            + ('<span style="text-align:right">12 meses</span>' if com_cresc else '') + '</div>']
    acum = 0.0
    for i, (nome, v, c) in enumerate(zip(top["nome"], top[valor], cresc), 1):
        acum += v
        lider = i == 1
        cor = LARANJA if lider else "#B4B2A9"
        if pd.isna(c):
            txt_c = '<span style="opacity:.6">–</span>'
        else:
            cor_c = "#1D7A46" if c >= 0 else "#B3261E"
            txt_c = f'<span style="color:{cor_c}">{"+" if c > 0.005 else ""}{c:.0%}</span>'
        html.append(
            f'<div style="{grade}">'
            f'<span style="font-size:17px;color:{LARANJA if lider else "#8C8C8C"};text-align:center;'
            f'font-weight:600">{i}</span>'
            f'<span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="{nome}">{nome}</span>'
            '<div style="height:10px;background:rgba(128,128,128,.15);border-radius:4px;overflow:hidden">'
            f'<div style="height:100%;width:{max(0.5, v / maior * 100):.1f}%;background:{cor};'
            'border-radius:4px"></div></div>'
            f'<span style="text-align:right;font-weight:600;font-variant-numeric:tabular-nums">'
            f'{_num(v / divisor, 1 if divisor >= 1e9 else 0)}</span>'
            f'<span style="{discreto}">{v / total:.0%}</span>'
            f'<span style="{discreto}">{acum / total:.0%}</span>'
            + (f'<span style="text-align:right;font-size:13px">{txt_c}</span>' if com_cresc else '')
            + '</div>')
    if len(d) > n:
        resto = d[valor].iloc[n:].sum()
        html.append(
            f'<div style="{grade};opacity:.75"><span></span>'
            f'<span>{rotulo_resto} {len(d) - n}</span>'
            '<div style="height:10px;background:rgba(128,128,128,.15);border-radius:4px;overflow:hidden">'
            f'<div style="height:100%;width:{max(0.5, min(100, resto / maior * 100)):.1f}%;'
            'background:#D3D1C7;border-radius:4px"></div></div>'
            f'<span style="text-align:right;font-variant-numeric:tabular-nums">{_num(resto / divisor, 1 if divisor >= 1e9 else 0)}</span>'
            f'<span style="{discreto}">{resto / total:.0%}</span>'
            f'<span style="{discreto}">100%</span>' + ('<span></span>' if com_cresc else '') + '</div>')
    html.append("</div>")
    return "".join(html)


VERDE, AMBAR, VERMELHO = "#1D7A46", "#C98A00", "#B3261E"


def cobertura_html(cob: pd.DataFrame, n: int = 10, lo: float = 0.5, hi: float = 1.5) -> str:
    """Halteres da cobertura do saldo pré-pago das n IPs com maior saldo: ponto vazio = mínima,
    cheio = máxima, cor pelo status (cobre na mínima, só na máxima, abaixo de 95%). A faixa
    cinza marca a tolerância de 95% a 100%. Valores fora da escala ficam presos na borda com
    uma seta, e o rótulo mostra sempre o valor real."""
    top = cob.dropna(subset=["cobertura_min", "cobertura_max"]).nlargest(n, "prepago_ip")
    if top.empty:
        return ""
    W, L, R, T, rh = 680, 160, 100, 14, 32
    H = T + len(top) * rh + 26
    x = lambda v: L + (max(lo, min(hi, v)) - lo) / (hi - lo) * (W - L - R)
    def cor(mn, mx):
        return VERDE if mn >= 1 else (AMBAR if mx >= 0.95 else VERMELHO)
    def pct(v):
        return "acima de 200%" if v > 2 else f"{v:.0%}"
    alto = T - 6 + len(top) * rh
    svg = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" '
           'aria-label="Cobertura mínima e máxima do saldo pré-pago das maiores IPs" '
           'style="font-family:Arial,sans-serif;color:inherit">',
           f'<rect x="{x(.95):.1f}" y="{T - 6}" width="{x(1) - x(.95):.1f}" height="{alto - T + 6}" '
           'fill="currentColor" fill-opacity=".07"/>']
    passo = 0.1 if hi - lo <= 1.2 else 0.25
    t = lo
    tracejado = ' stroke-dasharray="4 3"'
    while t <= hi + 1e-9:
        cem = abs(t - 1) < 1e-9
        svg.append(f'<line x1="{x(t):.1f}" x2="{x(t):.1f}" y1="{T - 6}" y2="{alto}" stroke="currentColor" '
                   f'stroke-opacity="{.55 if cem else .12}"{tracejado if cem else ""}/>'
                   f'<text x="{x(t):.1f}" y="{H - 6}" text-anchor="middle" font-size="11" '
                   f'fill="currentColor" fill-opacity=".6">{t:.0%}</text>')
        t += passo
    for i, r in enumerate(top.itertuples()):
        y = T + i * rh + 8
        c = cor(r.cobertura_min, r.cobertura_max)
        x1, x2 = x(r.cobertura_min), x(r.cobertura_max)
        nome = r.nome if len(r.nome) <= 22 else r.nome[:21] + "…"
        svg.append(f'<g><title>{r.nome}: mínima {pct(r.cobertura_min)}, máxima {pct(r.cobertura_max)}</title>'
                   f'<text x="{L - 22}" y="{y + 4}" text-anchor="end" font-size="12" fill="currentColor">{nome}</text>'
                   f'<line x1="{x1:.1f}" x2="{x2:.1f}" y1="{y}" y2="{y}" stroke="{c}" stroke-width="3" '
                   'stroke-linecap="round"/>')
        for v, xv in ((r.cobertura_min, x1), (r.cobertura_max, x2)):
            if v > hi:
                svg.append(f'<path d="M{xv + 8:.1f} {y - 5} L{xv + 15:.1f} {y} L{xv + 8:.1f} {y + 5} Z" fill="{c}"/>')
            elif v < lo:
                svg.append(f'<path d="M{xv - 8:.1f} {y - 5} L{xv - 15:.1f} {y} L{xv - 8:.1f} {y + 5} Z" fill="{c}"/>')
        svg.append(f'<circle cx="{x1:.1f}" cy="{y}" r="5" fill="white" stroke="{c}" stroke-width="2"/>'
                   f'<circle cx="{x2:.1f}" cy="{y}" r="5" fill="{c}"/>')
        rot = pct(r.cobertura_min) if round(r.cobertura_min, 2) == round(r.cobertura_max, 2) else \
            f"{pct(r.cobertura_min)} – {pct(r.cobertura_max)}"
        svg.append(f'<text x="{W - R + 22}" y="{y + 4}" font-size="11" fill="currentColor" '
                   f'fill-opacity=".7">{rot.replace("acima de ", "&gt;")}</text></g>')
    svg.append("</svg>")
    legenda = "".join(
        f'<span style="display:inline-flex;align-items:center;gap:5px;margin-right:16px">'
        f'<span style="width:10px;height:10px;border-radius:2px;background:{c}"></span>{t}</span>'
        for c, t in ((VERDE, "Cobre na mínima"), (AMBAR, "Cobre só na máxima"),
                     (VERMELHO, "Abaixo de 95%")))
    return (f'<div translate="no" class="notranslate" style="font-family:Arial,sans-serif"><div style="font-size:12px;opacity:.75;'
            f'margin-bottom:4px">{legenda}</div>{"".join(svg)}</div>')


def rotulo_tri(anomes: int) -> str:
    """202606 -> 2T26."""
    return f"{(anomes % 100) // 3}T{str(anomes // 100)[2:]}"


def _unidade(valores) -> tuple[float, str]:
    m = pd.Series(valores, dtype="float64").abs().max()
    if pd.notna(m) and m >= 1e9:
        return 1e9, "R$ bilhões"
    if pd.notna(m) and m >= 1e6:
        return 1e6, "R$ milhões"
    return 1e3, "R$ mil"


def grafico_trimestral(series: dict[str, pd.DataFrame], media: bool = True,
                       destaque: int | None = None):
    """Barras por trimestre (lucro, saldo...). series: nome -> DataFrame com anomes e valor.
    Eixo em trimestres (1T25...), valor em cima das barras e unidade escolhida pelo tamanho.
    Uma empresa: anteriores em cinza, último trimestre em laranja, prejuízo em vermelho e a
    média dos últimos 4 trimestres tracejada (media=False para saldos). destaque: o trimestre
    em laranja e base do subtítulo (padrão: o último). Várias: cada uma na sua cor, com os trimestres
    anteriores mais claros e o último cheio. Devolve (figura, subtítulo)."""
    import plotly.graph_objects as go
    series = {n: d.dropna(subset=["valor"]).sort_values("anomes") for n, d in series.items()}
    series = {n: d for n, d in series.items() if len(d)}
    fig = go.Figure()
    if not series:
        return fig, ""
    todos = pd.concat(series.values())
    div, unidade = _unidade(todos["valor"])
    ordem = [rotulo_tri(a) for a in sorted(todos["anomes"].unique())]
    ultimo = destaque if destaque in set(todos["anomes"]) else todos["anomes"].max()
    uma = len(series) == 1
    rotulos = len(series) <= 2
    for i, (nome, d) in enumerate(series.items()):
        x = [rotulo_tri(a) for a in d["anomes"]]
        y = d["valor"] / div
        if uma:
            cores = [VERMELHO if v < 0 else (LARANJA if a == ultimo else "#B4B2A9")
                     for a, v in zip(d["anomes"], d["valor"])]
            opac = None
        else:
            cores = PALETA[i % len(PALETA)]
            opac = [1 if a == d["anomes"].max() else 0.45 for a in d["anomes"]]
        fig.add_bar(x=x, y=y, name=nome, marker=dict(color=cores, opacity=opac),
                    text=[_num(v, 1 if abs(v) < 100 else 0) for v in y] if rotulos else None, textposition="outside",
                    textfont=dict(size=11, color=PRETO), cliponaxis=False,
                    hovertemplate=f"{nome}<br>%{{x}}: R$ %{{y:,.1f}} {unidade[3:]}<extra></extra>")
        if uma and media and len(d) >= 4:
            mm = d["valor"].rolling(4).mean() / div
            fig.add_scatter(x=x, y=mm, mode="lines", name="Média dos últimos 4 trimestres",
                            line=dict(color="#444441", width=2, dash="dash"),
                            hovertemplate="Média 4 tri: R$ %{y:,.1f}<extra></extra>")
    fig.update_layout(barmode="group", bargap=0.25, showlegend=not uma or len(fig.data) > 1)
    fig.update_xaxes(type="category", categoryorder="array", categoryarray=ordem)
    fig.update_yaxes(title_text=unidade, tickformat=",.1f" if div == 1e9 else ",.0f")
    subtitulo = ""
    if uma:
        d = next(iter(series.values()))
        atual = d[d["anomes"] <= ultimo].iloc[-1]
        ant = d[d["anomes"] == atual["anomes"] - 100]
        subtitulo = f"{rotulo_tri(int(atual['anomes']))}: {fmt_brl(atual['valor'])}"
        if len(ant) and ant["valor"].iloc[0] > 0 and atual["valor"] > 0:
            var = atual["valor"] / ant["valor"].iloc[0] - 1
            subtitulo += (f" · {'+' if var >= 0 else ''}{fmt_pct(var, 0)} contra o "
                          f"{rotulo_tri(int(ant['anomes'].iloc[0]))}")
        if media and len(d) >= 4:
            subtitulo += " · linha tracejada: média dos últimos 4 trimestres"
    return fig, subtitulo




grafico_lucro_trimestral = grafico_trimestral


def grafico_indice_segmentos(grp: pd.DataFrame, destaque: str, ate: int | None = None):
    """Ativo de cada segmento em base 100 na primeira data-base, até a data escolhida. O
    segmento em destaque em laranja, o sistema todo em preto tracejado, os demais em cinza,
    cada linha com o nome e o índice final na ponta. Devolve (figura, data-base da base)."""
    import plotly.graph_objects as go
    ev = grp if ate is None else grp[grp["anomes"] <= ate]
    piv = ev.pivot_table(index="anomes", columns="grupo", values="ativo_total_grupo").sort_index()
    piv = piv.dropna(axis=1, how="any")
    base = int(piv.index[0])
    idx = piv / piv.iloc[0] * 100
    x = [rotulo_tri(int(a)) for a in idx.index]
    fig = go.Figure()
    finais = []
    ordem = sorted(idx.columns, key=lambda g: (g == destaque, g == "Todo o sistema"))
    for g in ordem:
        if g == destaque:
            cor, larg, traco = LARANJA, 3.5, None
        elif g == "Todo o sistema":
            cor, larg, traco = PRETO, 2, "dash"
        else:
            cor, larg, traco = "#B4B2A9", 1.5, None
        fig.add_scatter(x=x, y=idx[g], mode="lines", name=g, line=dict(color=cor, width=larg, dash=traco),
                        hovertemplate=f"{g}<br>%{{x}}: %{{y:.0f}}<extra></extra>")
        finais.append([g, float(idx[g].iloc[-1]), cor, g in (destaque, "Todo o sistema")])
    # rótulos na ponta, afastados para não se sobreporem
    finais.sort(key=lambda f: f[1])
    faixa = max(1.0, (idx.max().max() - idx.min().min()))
    passo = faixa * 0.065
    pos = []
    for f in finais:
        y = f[1] if not pos or f[1] - pos[-1] >= passo else pos[-1] + passo
        pos.append(y)
    for f, y in zip(finais, pos):
        fig.add_annotation(x=x[-1], y=y, text=f"{f[0]} {f[1]:.0f}", xanchor="left", xshift=8,
                           showarrow=False, font=dict(size=11, color=f[2] if f[3] else "#6F6E69"),
                           yanchor="middle")
    fig.add_hline(y=100, line_color="#D9D9D9", line_width=1)
    estilo_grafico(fig)
    fig.update_layout(showlegend=False, margin=dict(l=10, r=190, t=20, b=10))
    fig.update_xaxes(type="category")
    fig.update_yaxes(title_text="Índice (base 100)")
    return fig, base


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
