"""
Relatório trimestral do segmento de instituições de pagamento, em PDF.

Lê os dados do app (data/app/) e monta um panorama de até 3 páginas para uma data-base:
indicadores com variação no trimestre e em 12 meses, destaques escritos a partir dos
números, gráficos (ativo, lucro, medianas e alertas), maiores instituições, maiores
crescimentos, contas pré-pagas e cobertura, IPs em grupos de outros segmentos e mudanças
na lista de alertas. Nada é escrito à mão: os textos mudam sozinhos a cada data-base.

Uso (na raiz do projeto, com o venv ativo):
  python src/gerar_relatorio.py                    # data-base mais recente
  python src/gerar_relatorio.py --data-base 202603
  python src/gerar_relatorio.py --resumo-md        # só os destaques em Markdown (usado no aviso do GitHub)

Saída: relatorios/panorama_ips_AAAAMM.pdf
"""
from __future__ import annotations

import argparse
import io
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.enums import TA_LEFT  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.lib.fonts import addMapping  # noqa: E402,F401
from reportlab.pdfbase import pdfmetrics  # noqa: E402
from reportlab.pdfbase.pdfmetrics import registerFontFamily  # noqa: E402
from reportlab.pdfbase.ttfonts import TTFont  # noqa: E402
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph,  # noqa: E402
                                SimpleDocTemplate, Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
APP_DATA = ROOT / "data" / "app"
SAIDA = ROOT / "relatorios"

# Identidade visual RF Analytics
LARANJA = "#F56600"
PRETO = "#111111"
CINZA = "#6B6B6B"
CINZA_CLARO = "#E8E4DD"
CINZA_BARRA = "#B4B2A9"
VERDE, AMBAR, VERMELHO = "#1D7A46", "#C98A00", "#B3261E"
FUNDO = "#FAFAF8"

URL_PAINEL = "robertofogaca.com.br/painel"


# ---------------------------------------------------------------- fontes
def _registrar_fontes() -> tuple[str, str]:
    """Arial (Windows) ou Liberation Sans (Linux, mesmas medidas). Sem elas, Helvetica."""
    candidatos = [
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
        ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
    ]
    for normal, negrito in candidatos:
        if Path(normal).exists() and Path(negrito).exists():
            pdfmetrics.registerFont(TTFont("RF", normal))
            pdfmetrics.registerFont(TTFont("RF-Bold", negrito))
            registerFontFamily("RF", normal="RF", bold="RF-Bold", italic="RF", boldItalic="RF-Bold")
            return "RF", "RF-Bold"
    return "Helvetica", "Helvetica-Bold"


FONTE, FONTE_B = _registrar_fontes()
plt.rcParams.update({
    "font.family": ["Arial", "Liberation Sans", "DejaVu Sans"],
    "font.size": 9, "axes.edgecolor": CINZA_CLARO, "axes.labelcolor": CINZA,
    "xtick.color": CINZA, "ytick.color": CINZA, "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "axes.grid.axis": "y",
    "grid.color": CINZA_CLARO, "grid.linewidth": .6,
})

E = {  # estilos de texto
    "titulo": ParagraphStyle("t", fontName=FONTE_B, fontSize=20, leading=24, textColor=PRETO),
    "sub": ParagraphStyle("s", fontName=FONTE, fontSize=10.5, leading=14, textColor=CINZA),
    "kicker": ParagraphStyle("k", fontName=FONTE_B, fontSize=8, leading=10, textColor=LARANJA),
    "h2": ParagraphStyle("h2", fontName=FONTE_B, fontSize=13, leading=16, textColor=PRETO,
                         spaceBefore=10, spaceAfter=6),
    "h2c": ParagraphStyle("h2c", fontName=FONTE_B, fontSize=11, leading=14, textColor=PRETO,
                          spaceBefore=4, spaceAfter=3),
    "p": ParagraphStyle("p", fontName=FONTE, fontSize=9.5, leading=13.5, textColor=PRETO,
                        alignment=TA_LEFT),
    "nota": ParagraphStyle("n", fontName=FONTE, fontSize=7.5, leading=10, textColor=CINZA),
    "cel": ParagraphStyle("c", fontName=FONTE, fontSize=8.5, leading=11, textColor=PRETO),
    "kpi_rot": ParagraphStyle("kr", fontName=FONTE, fontSize=7.5, leading=10, textColor=CINZA),
    "kpi_val": ParagraphStyle("kv", fontName=FONTE_B, fontSize=16, leading=20, textColor=PRETO),
    "kpi_var": ParagraphStyle("kx", fontName=FONTE, fontSize=7.5, leading=10, textColor=CINZA),
}


# ---------------------------------------------------------------- formatação
def num(v: float, casas: int = 1) -> str:
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def brl(v) -> str:
    if pd.isna(v):
        return "–"
    for div, suf in ((1e9, "bi"), (1e6, "mi"), (1e3, "mil")):
        if abs(v) >= div:
            return f"R$ {num(v / div)} {suf}"
    return f"R$ {num(v, 0)}"


def pct(v, casas: int = 1) -> str:
    return "–" if pd.isna(v) else f"{num(v * 100, casas)}%"


def var_pct(atual, antes) -> str:
    if pd.isna(atual) or pd.isna(antes) or antes == 0:
        return "–"
    v = atual / antes - 1
    return f"{'+' if v >= 0 else ''}{num(v * 100)}%"


def var_pp(atual, antes) -> str:
    if pd.isna(atual) or pd.isna(antes):
        return "–"
    v = (atual - antes) * 100
    return f"{'+' if v >= 0 else ''}{num(v)} p.p."


def var_n(atual, antes) -> str:
    if pd.isna(atual) or pd.isna(antes):
        return "–"
    v = int(atual - antes)
    return f"{'+' if v >= 0 else ''}{v}"


def rotulo_tri(anomes: int) -> str:
    """202606 -> 2T26."""
    return f"{(anomes % 100) // 3}T{str(anomes // 100)[2:]}"


def nome_curto_ip(s: pd.Series) -> pd.Series:
    """Razão social sem o tipo e a forma jurídica: "PICPAY INSTITUIÇÃO DE PAGAMENTO S.A." -> "PICPAY"."""
    curto = (s.str.replace(r"(?i)\s*-?\s*INSTITUI[ÇC][ÃA]O DE PAGAMENTOS?\b", "", regex=True)
              .str.replace(r"(?i)\b(S\.?/?A\.?|LTDA\.?|EIRELI)(?=\s|$)", "", regex=True)
              .str.replace(r"\s*-\s*$", "", regex=True)
              .str.replace(r"\s{2,}", " ", regex=True).str.strip(" .-"))
    return curto.where(curto.str.len() > 0, s)


def rotulo(anomes: int) -> str:
    return f"{anomes % 100:02d}/{anomes // 100}"


# ---------------------------------------------------------------- dados
def carregar_individual() -> pd.DataFrame | None:
    arq = APP_DATA / "mart_ip_individual.parquet"
    if not arq.exists():
        return None
    ip = pd.read_parquet(arq)
    ip["nome_curto"] = nome_curto_ip(ip["nome"])
    ip["grupo_curto"] = (ip["nome_conglomerado"].fillna("")
                         .str.replace(r"\s*-\s*PRUDENCIAL$", "", regex=True).str.strip())
    return ip


def carregar() -> tuple[pd.DataFrame, pd.DataFrame]:
    ind = pd.read_parquet(APP_DATA / "mart_indicadores.parquet")
    seg = pd.read_parquet(APP_DATA / "mart_segmento.parquet").sort_values("anomes")
    ind["nome"] = (ind["nome_conglomerado"]
                   .str.replace(r"\s*-\s*PRUDENCIAL$", "", regex=True)
                   .str.replace(r"\s+IP$", "", regex=True).str.strip())
    for col in ("alerta_basileia_3_quedas", "alerta_pl_negativo", "alerta_prejuizo_12m",
                "basileia_nao_comparavel"):
        ind[col] = ind[col].astype("boolean").fillna(False).astype(bool)
    return ind, seg


def resumo_data(ind: pd.DataFrame, seg: pd.DataFrame, anomes: int) -> dict | None:
    s = seg[seg.anomes == anomes]
    if s.empty:
        return None
    s = s.iloc[0]
    d = ind[ind.anomes == anomes]
    tem_12m = d["lucro_12m"].notna().any()
    return {
        "anomes": anomes, "n": s.n_conglomerados, "ativo": s.ativo_total_segmento,
        "basileia": s.mediana_basileia, "roe": s.mediana_roe_12m,
        "top5": d.nlargest(5, "ativo_total")["ativo_total"].sum() / d["ativo_total"].sum(),
        "prejuizo": d.alerta_prejuizo_12m.sum() if tem_12m else float("nan"),
        "quedas": d.alerta_basileia_3_quedas.sum(), "pl_neg": d.alerta_pl_negativo.sum(),
        "nomes_prejuizo": set(d.loc[d.alerta_prejuizo_12m, "nome"]) if tem_12m else set(),
        "codigos": set(d.cod_conglomerado),
    }


def destaques(a: dict, t: dict | None, y: dict | None, ind: pd.DataFrame) -> list[str]:
    """Frases montadas a partir dos números (nenhum texto fixo de conclusão)."""
    out = []
    frase = f"O ativo do segmento somou <b>{brl(a['ativo'])}</b>"
    partes = []
    if y:
        partes.append(f"{var_pct(a['ativo'], y['ativo'])} em 12 meses")
    if t:
        partes.append(f"{var_pct(a['ativo'], t['ativo'])} no trimestre")
    out.append(frase + (f" ({', '.join(partes)})." if partes else "."))

    if t:
        out.append(f"O Índice de Basileia mediano ficou em <b>{pct(a['basileia'])}</b> "
                   f"({var_pp(a['basileia'], t['basileia'])} no trimestre) e o ROE mediano de "
                   f"12 meses em <b>{pct(a['roe'])}</b> ({var_pp(a['roe'], t['roe'])}).")
    out.append(f"Os 5 maiores conglomerados concentram <b>{pct(a['top5'])}</b> do ativo do segmento.")

    if t and not pd.isna(a["prejuizo"]):
        entraram = len(a["nomes_prejuizo"] - t["nomes_prejuizo"])
        sairam = len(t["nomes_prejuizo"] - a["nomes_prejuizo"])
        out.append(f"<b>{int(a['prejuizo'])}</b> conglomerados acumulam prejuízo em 12 meses: "
                   f"{entraram} entraram e {sairam} saíram dessa lista no trimestre.")
    if t:
        novos = len(a["codigos"] - t["codigos"])
        saida = len(t["codigos"] - a["codigos"])
        if novos or saida:
            out.append(f"O universo passou de {int(t['n'])} para <b>{int(a['n'])}</b> conglomerados "
                       f"({novos} novos e {saida} que deixaram de aparecer).")

    d = ind[(ind.anomes == a["anomes"]) & (ind.ativo_total >= 1e9)].dropna(subset=["cresc_ativo_12m"])
    if not d.empty:
        r = d.nlargest(1, "cresc_ativo_12m").iloc[0]
        out.append(f"Entre os conglomerados com mais de R$ 1 bi em ativos, o maior crescimento em "
                   f"12 meses foi de <b>{r.nome}</b> ({var_pct(1 + r.cresc_ativo_12m, 1)}).")

    # lucro somado do segmento no trimestre, contra o mesmo trimestre do ano anterior
    luc = ind.groupby("anomes")["lucro_liquido_trim"].sum(min_count=1)
    if a["anomes"] in luc.index and pd.notna(luc[a["anomes"]]):
        frase = (f"O lucro somado dos conglomerados no {rotulo_tri(a['anomes'])} foi de "
                 f"<b>{brl(luc[a['anomes']])}</b>")
        ant = luc.get(a["anomes"] - 100)
        if ant is not None and pd.notna(ant) and ant > 0:
            frase += f" ({var_pct(luc[a['anomes']], ant)} contra o {rotulo_tri(a['anomes'] - 100)})"
        out.append(frase + ".")

    # saldo em contas pré-pagas
    if "conta_pagamento_prepaga" in ind:
        cp = ind[(ind.anomes == a["anomes"]) & (ind["conta_pagamento_prepaga"] > 0)]
        if not cp.empty:
            tot = cp["conta_pagamento_prepaga"].sum()
            ant = ind[(ind.anomes == a["anomes"] - 100)]["conta_pagamento_prepaga"].sum()
            maior = cp.nlargest(1, "conta_pagamento_prepaga").iloc[0]
            out.append(f"O saldo em contas pré-pagas somou <b>{brl(tot)}</b>"
                       + (f" ({var_pct(tot, ant)} em 12 meses)" if ant > 0 else "")
                       + f"; <b>{maior.nome}</b> concentra "
                       f"{pct(maior.conta_pagamento_prepaga / tot)} desse saldo.")

    # cobertura do saldo pré-pago (balancete COSIF da IP líder), quando já calculada
    if "cobertura_min" in ind:
        c = ind[(ind.anomes == a["anomes"]) & (ind["prepago_ip"] > 0)]
        if not c.empty:
            ok = int((c["cobertura_min"] >= 1).sum())
            baixo = int(c["alerta_cobertura"].astype("boolean").fillna(False).sum())
            out.append(f"Das <b>{len(c)}</b> IPs líderes com saldo em conta pré-paga, {ok} têm "
                       f"cobertura de 100% ou mais só nas contas específicas da Res. BCB 80 e "
                       f"<b>{baixo}</b> ficam abaixo de 95% mesmo somando Conta PI e compromissadas.")

    return out


# ---------------------------------------------------------------- gráficos
def _png(fig) -> io.BytesIO:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    buf.seek(0)
    return buf


def _barras_tri(ax, anomes: list[int], valores: pd.Series, titulo: str, media: bool = False) -> None:
    """Barras por trimestre no modelo do painel: anteriores em cinza, último em laranja,
    negativos em vermelho, valor em cima de cada barra e, se media=True, a média dos
    últimos 4 trimestres tracejada. O título leva o último valor e a variação contra o
    mesmo trimestre do ano anterior."""
    v = pd.Series(list(valores), index=anomes, dtype="float64")
    div, unid = ((1e9, "bi") if v.abs().max() >= 1e9 else (1e6, "mi"))
    x = [rotulo_tri(a) for a in anomes]
    cores = [VERMELHO if val < 0 else (LARANJA if k == len(v) - 1 else CINZA_BARRA)
             for k, val in enumerate(v)]
    barras = ax.bar(x, v / div, color=cores, width=.68, zorder=2)
    for b, val in zip(barras, v / div):
        ax.annotate(num(val, 1 if abs(val) < 100 else 0), (b.get_x() + b.get_width() / 2, max(val, 0)),
                    xytext=(0, 2), textcoords="offset points", ha="center", va="bottom",
                    fontsize=6, color=PRETO)
    if media and len(v) >= 4:
        ax.plot(x, v.rolling(4).mean() / div, color="#444441", lw=1.3, ls="--", zorder=3,
                label="Média dos últimos 4 trimestres")
        ax.legend(frameon=False, fontsize=6.5, loc="upper left")
    ult, ant = anomes[-1], anomes[-1] - 100
    sub = f"{rotulo_tri(ult)}: {brl(v.iloc[-1])}"
    if ant in v.index and v[ant] > 0 and v.iloc[-1] > 0:
        sub += f" · {var_pct(v.iloc[-1], v[ant])} contra o {rotulo_tri(ant)}"
    ax.set_title(f"{titulo} (R$ {unid})", loc="left", fontsize=9.5, color=PRETO, fontweight="bold",
                 pad=14)
    ax.text(0, 1.02, sub, transform=ax.transAxes, fontsize=7, color=CINZA)
    ax.tick_params(axis="x", labelsize=6.5)
    ax.tick_params(axis="y", labelsize=6.5)
    ax.margins(y=.12)
    ax.set_ylim(bottom=min(0, (v / div).min() * 1.15))


def _halteres(ax, cob: pd.DataFrame, lo: float = .5, hi: float = 1.5) -> None:
    """Cobertura mínima (ponto vazio) e máxima (cheio) das IPs com maior saldo pré-pago."""
    top = cob.nlargest(10, "prepago_ip").iloc[::-1]
    cor = lambda mn, mx: VERDE if mn >= 1 else (AMBAR if mx >= .95 else VERMELHO)  # noqa: E731
    clip = lambda v: min(max(v, lo), hi)  # noqa: E731
    ax.axvspan(.95, 1, color=CINZA_CLARO, alpha=.6, zorder=0)
    ax.axvline(1, color=CINZA, lw=.8, ls="--", zorder=1)
    for k, r in enumerate(top.itertuples()):
        c = cor(r.cobertura_min, r.cobertura_max)
        x1, x2 = clip(r.cobertura_min), clip(r.cobertura_max)
        ax.plot([x1, x2], [k, k], color=c, lw=2.2, solid_capstyle="round", zorder=2)
        ax.scatter([x1], [k], s=26, facecolor="white", edgecolor=c, linewidth=1.4, zorder=3)
        ax.scatter([x2], [k], s=26, color=c, zorder=3)
        if r.cobertura_max > hi:
            ax.annotate("", (hi + .045, k), (hi + .01, k), arrowprops=dict(arrowstyle="-|>", color=c, lw=1))
        if r.cobertura_min < lo:
            ax.annotate("", (lo - .045, k), (lo - .01, k), arrowprops=dict(arrowstyle="-|>", color=c, lw=1))
        f = lambda v: "> 200%" if v > 2 else pct(v, 0)  # noqa: E731
        txt = f(r.cobertura_min) if round(r.cobertura_min, 2) == round(r.cobertura_max, 2) \
            else f"{f(r.cobertura_min)} – {f(r.cobertura_max)}"
        ax.text(hi + .07, k, txt, va="center", fontsize=6.5, color=CINZA)
    ax.set_yticks(range(len(top)), list(top["nome"]), fontsize=7)
    ax.set_xlim(lo - .06, hi + .06)
    ax.set_xticks([lo + i / 10 for i in range(int(round((hi - lo) * 10)) + 1)],
                  [pct(lo + i / 10, 0) for i in range(int(round((hi - lo) * 10)) + 1)], fontsize=6.5)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=CINZA_CLARO, lw=.5)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    for c, t, xx in ((VERDE, "Cobre na mínima", 0), (AMBAR, "Cobre só na máxima", .3),
                     (VERMELHO, "Abaixo de 95%", .62)):
        ax.text(xx, 1.04, "■", color=c, transform=ax.transAxes, fontsize=8)
        ax.text(xx + .03, 1.04, t, color=CINZA, transform=ax.transAxes, fontsize=7)


def graficos(seg: pd.DataFrame, ind: pd.DataFrame, anomes: int) -> dict[str, io.BytesIO]:
    s = seg[seg.anomes <= anomes]
    x = [rotulo_tri(int(a)) for a in s.anomes]
    out = {}

    fig, ax = plt.subplots(figsize=(4.2, 2.5))
    _barras_tri(ax, list(s.anomes), s.ativo_total_segmento, "Ativo total do segmento")
    out["ativo"] = _png(fig)

    luc = ind[ind.anomes <= anomes].groupby("anomes")["lucro_liquido_trim"].sum(min_count=1).dropna()
    fig, ax = plt.subplots(figsize=(4.2, 2.5))
    _barras_tri(ax, list(luc.index), luc, "Lucro somado por trimestre", media=True)
    out["lucro"] = _png(fig)

    fig, ax = plt.subplots(figsize=(4.2, 2.4))
    ax.plot(x, s.mediana_basileia * 100, color=LARANJA, lw=2.2, marker="o", ms=3, label="Basileia")
    ax.plot(x, s.mediana_roe_12m * 100, color=PRETO, lw=1.6, marker="o", ms=3, label="ROE 12m")
    ax.set_title("Medianas do segmento (%)", loc="left", fontsize=9.5, color=PRETO, fontweight="bold")
    ax.tick_params(axis="x", labelsize=6.5)
    ax.set_ylim(bottom=0)
    ax.legend(frameon=False, fontsize=7, loc="upper left", ncol=2)
    out["medianas"] = _png(fig)

    d = ind[ind.anomes <= anomes]
    al = d.groupby("anomes").agg(prej=("alerta_prejuizo_12m", "sum"),
                                 quedas=("alerta_basileia_3_quedas", "sum"),
                                 pl=("alerta_pl_negativo", "sum"),
                                 tem=("lucro_12m", lambda v: v.notna().any())).reset_index()
    al.loc[~al.tem, "prej"] = float("nan")
    xa = [rotulo_tri(int(a)) for a in al.anomes]
    fig, ax = plt.subplots(figsize=(4.2, 2.4))
    ax.plot(xa, al.prej, color=LARANJA, lw=2.2, marker="o", ms=3, label="Prejuízo em 12 meses")
    ax.plot(xa, al.quedas, color=PRETO, lw=1.6, marker="o", ms=3, label="Basileia em queda 3 tri")
    ax.plot(xa, al.pl, color="#A6A6A6", lw=1.6, marker="o", ms=3, label="PL negativo")
    ax.set_title("Alertas (nº de conglomerados)", loc="left", fontsize=9.5,
                 color=PRETO, fontweight="bold")
    ax.tick_params(axis="x", labelsize=6.5)
    ax.set_ylim(bottom=0)
    ax.legend(frameon=False, fontsize=6.5, loc="upper left", ncol=1)
    out["alertas"] = _png(fig)

    if "conta_pagamento_segmento" in s:
        sc = s.dropna(subset=["conta_pagamento_segmento"])
        sc = sc[sc.conta_pagamento_segmento > 0]
        if len(sc):
            fig, ax = plt.subplots(figsize=(4.2, 2.5))
            _barras_tri(ax, list(sc.anomes), sc.conta_pagamento_segmento, "Saldo em contas pré-pagas")
            out["saldo"] = _png(fig)

    if "cobertura_min" in ind:
        cob = ind[(ind.anomes == anomes) & (ind["prepago_ip"] > 0)].dropna(
            subset=["cobertura_min", "cobertura_max"])
        if len(cob):
            fig, ax = plt.subplots(figsize=(7.6, 2.85))
            _halteres(ax, cob)
            out["cobertura"] = _png(fig)
    return out


def _tabela(linhas: list[list], larguras: list[float], alinhar_dir_desde: int = 1) -> Table:
    t = Table(linhas, colWidths=larguras, repeatRows=1)
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), FONTE_B, 8),
        ("FONT", (0, 1), (-1, -1), FONTE, 8.5),
        ("TEXTCOLOR", (0, 0), (-1, 0), CINZA),
        ("LINEBELOW", (0, 0), (-1, 0), .8, colors.HexColor(PRETO)),
        ("LINEBELOW", (0, 1), (-1, -1), .4, colors.HexColor(CINZA_CLARO)),
        ("ALIGN", (alinhar_dir_desde, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 2.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6),
        ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def _kpis(a: dict, t: dict | None, y: dict | None) -> Table:
    itens = [
        ("Conglomerados", str(int(a["n"])), var_n(a["n"], t and t["n"]), var_n(a["n"], y and y["n"])),
        ("Ativo total", brl(a["ativo"]), var_pct(a["ativo"], t and t["ativo"]), var_pct(a["ativo"], y and y["ativo"])),
        ("Basileia mediano", pct(a["basileia"]), var_pp(a["basileia"], t and t["basileia"]),
         var_pp(a["basileia"], y and y["basileia"])),
        ("ROE mediano 12m", pct(a["roe"]), var_pp(a["roe"], t and t["roe"]), var_pp(a["roe"], y and y["roe"])),
        ("Ativo nos 5 maiores", pct(a["top5"]), var_pp(a["top5"], t and t["top5"]), var_pp(a["top5"], y and y["top5"])),
        ("Prejuízo em 12 meses", "–" if pd.isna(a["prejuizo"]) else str(int(a["prejuizo"])),
         var_n(a["prejuizo"], t and t["prejuizo"]), var_n(a["prejuizo"], y and y["prejuizo"])),
    ]
    celulas = []
    for rot, val, vt, vy in itens:
        celulas.append([
            Paragraph(rot.upper(), E["kpi_rot"]),
            Paragraph(val, E["kpi_val"]),
            Paragraph(f"trimestre {vt} · 12 meses {vy}", E["kpi_var"]),
        ])
    grade = [[celulas[i], celulas[i + 1], celulas[i + 2]] for i in (0, 3)]
    blocos = [[Table([[c[0]], [c[1]], [c[2]]], colWidths=[56 * mm],
                     style=[("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 1),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]) for c in linha] for linha in grade]
    t = Table(blocos, colWidths=[60 * mm] * 3)
    t.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), .6, colors.HexColor(CINZA_CLARO)),
        ("INNERGRID", (0, 0), (-1, -1), .6, colors.HexColor(CINZA_CLARO)),
        ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7), ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return t


# ---------------------------------------------------------------- PDF
def _rodape(canvas, doc, data_base: str) -> None:
    canvas.saveState()
    w, h = A4
    canvas.setFillColor(colors.HexColor(LARANJA))
    canvas.rect(0, h - 6, w, 6, stroke=0, fill=1)
    canvas.setFont(FONTE_B, 8)
    canvas.setFillColor(colors.HexColor(PRETO))
    canvas.drawString(18 * mm, 10 * mm, "RF Analytics")
    canvas.setFont(FONTE, 8)
    canvas.setFillColor(colors.HexColor(CINZA))
    canvas.drawString(18 * mm + pdfmetrics.stringWidth("RF Analytics ", FONTE_B, 8), 10 * mm,
                      f"· Roberto Fogaça · Panorama das instituições de pagamento · data-base {data_base}")
    canvas.drawRightString(w - 18 * mm, 10 * mm, f"{URL_PAINEL} · {doc.page}")
    canvas.restoreState()


def gerar(anomes: int | None = None, saida: Path = SAIDA) -> Path:
    ind, seg = carregar()
    meta = json.loads((APP_DATA / "metadata.json").read_text(encoding="utf-8"))
    anomes = anomes or meta["ultima_data_base"]
    datas = list(seg.anomes)
    if anomes not in datas:
        raise SystemExit(f"Data-base {anomes} não existe nos dados. Disponíveis: {datas}")
    i = datas.index(anomes)
    a = resumo_data(ind, seg, anomes)
    t = resumo_data(ind, seg, datas[i - 1]) if i > 0 else None
    y = resumo_data(ind, seg, anomes - 100)
    g = graficos(seg, ind, anomes)
    db = rotulo(anomes)
    d = ind[ind.anomes == anomes]

    hist = []
    hist += [Paragraph("PANORAMA TRIMESTRAL · DADOS PÚBLICOS DO BANCO CENTRAL (IF.DATA)", E["kicker"]),
             Spacer(1, 4),
             Paragraph(f"Instituições de pagamento em {db}", E["titulo"]), Spacer(1, 4),
             Paragraph("Solidez, rentabilidade e crescimento dos conglomerados prudenciais liderados "
                       "por instituições de pagamento. Variações contra o trimestre anterior e contra "
                       "a mesma data-base do ano anterior.", E["sub"]),
             Spacer(1, 12), _kpis(a, t, y), Spacer(1, 6),
             Paragraph("Destaques", E["h2"])]
    hist += [Paragraph(f"• {txt}", E["p"]) for txt in destaques(a, t, y, ind)]
    par = lambda e, d, h=51: Table([[Image(g[e], width=86 * mm, height=h * mm),  # noqa: E731
                                     Image(g[d], width=86 * mm, height=h * mm)]],
                             colWidths=[90 * mm, 90 * mm], style=[("LEFTPADDING", (0, 0), (-1, -1), 0)])
    hist += [Spacer(1, 8), par("ativo", "lucro"), PageBreak(), par("medianas", "alertas", 45)]

    # Página 2: maiores e maiores crescimentos
    top = d.nlargest(10, "ativo_total")
    linhas = [["#", "Conglomerado", "Ativo", "12 meses", "Basileia", "ROE 12m"]]
    for k, r in enumerate(top.itertuples(), 1):
        bas = "não comp." if r.basileia_nao_comparavel else pct(r.indice_basileia)
        linhas.append([k, Paragraph(r.nome, E["cel"]), brl(r.ativo_total),
                       "–" if pd.isna(r.cresc_ativo_12m) else var_pct(1 + r.cresc_ativo_12m, 1),
                       bas, pct(r.roe_12m)])
    hist += [Paragraph(f"Os 10 maiores por ativo em {db}", E["h2"]),
             _tabela(linhas, [8 * mm, 70 * mm, 28 * mm, 24 * mm, 24 * mm, 24 * mm], 2), Spacer(1, 10)]

    cres = d[d.ativo_total >= 1e9].dropna(subset=["cresc_ativo_12m"]).nlargest(3, "cresc_ativo_12m")
    if not cres.empty:
        linhas = [["Conglomerado", "Ativo", "Crescimento 12m", "ROE 12m"]]
        for r in cres.itertuples():
            linhas.append([Paragraph(r.nome, E["cel"]), brl(r.ativo_total),
                           var_pct(1 + r.cresc_ativo_12m, 1), pct(r.roe_12m)])
        hist += [KeepTogether([Paragraph("Maiores crescimentos do ativo em 12 meses", E["h2"]),
                               Paragraph("Entre os conglomerados com mais de R$ 1 bi em ativos. Saltos muito grandes "
                                         "costumam refletir aquisições ou reorganizações societárias.", E["nota"]),
                               Spacer(1, 4),
                               _tabela(linhas, [86 * mm, 32 * mm, 32 * mm, 28 * mm])]), Spacer(1, 10)]

    if t and not pd.isna(a["prejuizo"]):
        entraram = sorted(a["nomes_prejuizo"] - t["nomes_prejuizo"])
        sairam = sorted(t["nomes_prejuizo"] - a["nomes_prejuizo"])
        lista = lambda nomes: Paragraph("<br/>".join(nomes) if nomes else "Nenhum", E["cel"])  # noqa: E731
        bloco = _tabela([[f"Entraram na lista de prejuízo em 12 meses ({len(entraram)})",
                          f"Saíram da lista ({len(sairam)})"],
                         [lista(entraram), lista(sairam)]], [89 * mm, 89 * mm], alinhar_dir_desde=9)
        bloco.setStyle(TableStyle([("VALIGN", (0, 1), (-1, -1), "TOP")]))
        hist += [KeepTogether([Paragraph(f"Mudanças no trimestre ({rotulo(t['anomes'])} → {db})",
                                                       E["h2"]), bloco])]

    hist += [KeepTogether([Paragraph("Metodologia", E["h2c"]),
             Paragraph("<b>Universo:</b> instituições de pagamento autorizadas, ativas e que lideram o "
                       "próprio conglomerado prudencial; as que fazem parte de grupos bancários ficam de "
                       "fora, porque o Índice de Basileia delas é o do banco. <b>Lucro:</b> o IF.data "
                       "publica o lucro acumulado no semestre, convertido para trimestre antes de somar "
                       "12 meses. <b>Medianas:</b> usadas no lugar de médias para que instituições muito "
                       "pequenas não distorçam o segmento. Basileia acima de 100% é marcado como não "
                       "comparável. <b>Cobertura do saldo pré-pago:</b> balancete COSIF individual da IP "
                       "líder, a partir de 03/2025; a mínima usa o depósito de moeda eletrônica no BCB e os "
                       "títulos vinculados, a máxima soma Conta PI e compromissadas. <b>Visão individual:</b> "
                       "IF.data por CNPJ (relatório 1006).", E["nota"]),
             Spacer(1, 2),
             Paragraph(f"Fonte: Banco Central do Brasil, IF.data e balancetes COSIF (dados abertos, licença ODbL). "
                       f"Relatório gerado automaticamente em {pd.to_datetime(meta['atualizado_em']):%d/%m/%Y} "
                       f"pelo projeto painel-saude-financeira-bcb. Painel interativo: {URL_PAINEL}. "
                       "Material educacional, com dados públicos. Não é recomendação de investimento nem "
                       "avaliação de risco de nenhuma instituição.", E["nota"])])]

    hist += [PageBreak()]

    # contas pré-pagas: saldo por trimestre e 10 maiores saldos
    if "saldo" in g and "conta_pagamento_prepaga" in d:
        cp = d[d.conta_pagamento_prepaga > 0]
        tot = cp.conta_pagamento_prepaga.sum()
        linhas = [["#", "Conglomerado", "Saldo", "% seg.", "12 meses"]]
        for k, r in enumerate(cp.nlargest(10, "conta_pagamento_prepaga").itertuples(), 1):
            cr = getattr(r, "cresc_conta_pagamento_12m", float("nan"))
            linhas.append([k, Paragraph(r.nome, E["cel"]), brl(r.conta_pagamento_prepaga),
                           pct(r.conta_pagamento_prepaga / tot, 0),
                           "–" if pd.isna(cr) else var_pct(1 + cr, 1)])
        tab = _tabela(linhas, [6 * mm, 34 * mm, 19 * mm, 13 * mm, 16 * mm], 2)
        tab.setStyle(TableStyle([("FONT", (0, 1), (-1, -1), FONTE, 7.5),
                                 ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
        hist += [KeepTogether([
            Paragraph("Contas pré-pagas", E["h2"]),
            Paragraph(f"Saldo que os clientes mantêm nas contas de pagamento pré-pagas (COSIF 4193000009). "
                      f"<b>{len(cp)}</b> dos {len(d)} conglomerados têm saldo; os 10 maiores somam "
                      f"{pct(cp.nlargest(10, 'conta_pagamento_prepaga').conta_pagamento_prepaga.sum() / tot)} "
                      "do total.", E["p"]), Spacer(1, 4),
            Table([[Image(g["saldo"], width=84 * mm, height=48 * mm), tab]], colWidths=[90 * mm, 90 * mm],
                  style=[("LEFTPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "TOP")])]),
            Spacer(1, 2)]

    if "cobertura" in g:
        cob = d[(d.prepago_ip > 0)].dropna(subset=["cobertura_min", "cobertura_max"])
        top10 = cob.nlargest(10, "prepago_ip")
        ok = int((top10.cobertura_min >= 1).sum())
        abaixo = cob[cob.alerta_cobertura.astype("boolean").fillna(False)].sort_values(
            "prepago_ip", ascending=False)
        bloco = [Paragraph(f"Cobertura do saldo pré-pago: das {len(top10)} IPs com maior saldo, "
                           f"{ok} cobrem 100% já na leitura mínima", E["h2"]),
                 Paragraph("Pela Res. BCB 80/2021, o saldo precisa estar depositado no Banco Central ou em "
                           "títulos públicos federais. Ponto vazio: cobertura mínima (só as contas específicas "
                           "da norma). Ponto cheio: máxima (soma Conta PI e compromissadas). Faixa cinza: "
                           "tolerância de 95% a 100%. Fora da escala, a seta indica que o valor continua.",
                           E["nota"]), Spacer(1, 3),
                 Image(g["cobertura"], width=128 * mm, height=48 * mm)]
        if len(abaixo):
            nomes = ", ".join(f"{r.nome} ({pct(r.cobertura_max, 0)})" for r in abaixo.itertuples())
            bloco += [Spacer(1, 3), Paragraph(f"<b>Abaixo de 95% até na leitura máxima ({len(abaixo)}):</b> "
                                              f"{nomes}. Leitura do balancete, não verificação de "
                                              "cumprimento da norma.", E["nota"])]
        hist += [KeepTogether(bloco), Spacer(1, 2)]

    ip = carregar_individual()
    if ip is not None:
        fora = ip[(ip.anomes == anomes) & (~ip["lidera_conglomerado"].astype(bool))]
        if not fora.empty:
            linhas = [["IP", "Grupo", "Ativo", "Lucro 12m", "ROE 12m"]]
            for r in fora.nlargest(6, "ativo_total").itertuples():
                linhas.append([Paragraph(r.nome_curto, E["cel"]), Paragraph(r.grupo_curto, E["cel"]),
                               brl(r.ativo_total), brl(r.lucro_12m), pct(r.roe_12m)])
            hist += [KeepTogether([
                Paragraph("IPs dentro de grupos de outros segmentos", E["h2"]),
                Paragraph(f"Visão individual (pelo CNPJ) das {len(fora)} IPs que não lideram o próprio "
                          "conglomerado, como as adquirentes de bancos. Ficam fora do universo acima porque "
                          "o Índice de Basileia delas é o do grupo. As 6 maiores por ativo:", E["nota"]),
                Spacer(1, 3),
                _tabela(linhas, [52 * mm, 50 * mm, 26 * mm, 26 * mm, 22 * mm], 2)])]

    saida.mkdir(parents=True, exist_ok=True)
    arq = saida / f"panorama_ips_{anomes}.pdf"
    doc = SimpleDocTemplate(str(arq), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                            topMargin=16 * mm, bottomMargin=18 * mm,
                            title=f"Panorama das instituições de pagamento – {db}",
                            author="Roberto Fogaça · RF Analytics")
    doc.build(hist, onFirstPage=lambda c, dc: _rodape(c, dc, db),
              onLaterPages=lambda c, dc: _rodape(c, dc, db))
    return arq


def resumo_markdown(anomes: int | None = None) -> str:
    """Os destaques da data-base em Markdown (texto do aviso de data-base nova)."""
    ind, seg = carregar()
    datas = list(seg.anomes)
    anomes = anomes or datas[-1]
    i = datas.index(anomes)
    a = resumo_data(ind, seg, anomes)
    t = resumo_data(ind, seg, datas[i - 1]) if i > 0 else None
    y = resumo_data(ind, seg, anomes - 100)
    return "\n".join("- " + d.replace("<b>", "**").replace("</b>", "**") for d in destaques(a, t, y, ind))


def main() -> None:
    parser = argparse.ArgumentParser(description="Relatório trimestral do segmento em PDF")
    parser.add_argument("--data-base", type=int, help="AAAAMM (padrão: a mais recente)")
    parser.add_argument("--resumo-md", action="store_true", help="imprime só os destaques em Markdown")
    args = parser.parse_args()
    if args.resumo_md:
        print(resumo_markdown(args.data_base))
        return
    arq = gerar(args.data_base)
    print(f"Gerado: {arq.relative_to(ROOT)} ({arq.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
