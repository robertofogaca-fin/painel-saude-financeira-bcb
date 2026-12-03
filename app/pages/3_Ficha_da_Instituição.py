"""Histórico completo de uma instituição, com alertas."""
import plotly.graph_objects as go
import streamlit as st

from dados import (CINZA, INDICADORES, LARANJA, PRETO, carregar, csv_excel, estilo_grafico,
                   fmt_brl, fmt_pct, rodape, rotulo_data, tabela_numerica)

st.set_page_config(page_title="Ficha da instituição · RF Analytics", page_icon="📊", layout="wide")
ind, seg = carregar()

st.title("Ficha da instituição")
ultima = ind["anomes"].max()
ordem = ind[ind["anomes"] == ultima].sort_values("ativo_total", ascending=False)["nome"].tolist()
restantes = sorted(set(ind["nome"]) - set(ordem))
nome = st.selectbox("Instituição", ordem + restantes)

h = ind[ind["nome"] == nome].sort_values("anomes")
atual, anterior = h.iloc[-1], (h.iloc[-2] if len(h) > 1 else None)

st.markdown(f"**{atual.nome_ip_lider}** · CNPJ {atual.cnpj_ip_lider} · "
            f"Segmento {atual.segmento_prudencial if isinstance(atual.segmento_prudencial, str) else '–'} · {atual.uf if isinstance(atual.uf, str) else '–'} · "
            f"data-base {rotulo_data(int(atual.anomes))}")


def delta(col, tipo):
    if anterior is None or anterior[col] != anterior[col] or atual[col] != atual[col]:
        return None
    dif = atual[col] - anterior[col]
    if tipo == "pct":
        return f"{dif * 100:+.1f} p.p.".replace(".", ",", 1)
    return fmt_brl(dif)


c1, c2, c3, c4 = st.columns(4)
c1.metric("Ativo total", fmt_brl(atual.ativo_total), delta("ativo_total", "brl"))
c2.metric("Índice de Basileia", fmt_pct(atual.indice_basileia), delta("indice_basileia", "pct"))
c3.metric("ROE 12m", fmt_pct(atual.roe_12m), delta("roe_12m", "pct"))
c4.metric("PL / Ativo", fmt_pct(atual.pl_sobre_ativo), delta("pl_sobre_ativo", "pct"))

alertas = []
if atual.alerta_pl_negativo:
    alertas.append("Patrimônio líquido negativo.")
if atual.alerta_basileia_3_quedas:
    alertas.append("Índice de Basileia em queda por 3 trimestres seguidos.")
if atual.alerta_prejuizo_12m:
    alertas.append("Prejuízo acumulado nos últimos 12 meses.")
if atual.basileia_nao_comparavel:
    alertas.append("Basileia acima de 100%: ativo ponderado pelo risco muito pequeno, não comparável.")
for a in alertas:
    st.warning(a)

col_a, col_b = st.columns(2)
with col_a:
    st.subheader("Basileia vs. mediana do segmento")
    fig = go.Figure()
    fig.add_scatter(x=h.data_base, y=h.indice_basileia, name=nome, mode="lines+markers",
                    line=dict(color=LARANJA, width=3))
    s = seg.sort_values("anomes")
    fig.add_scatter(x=s.data_base, y=s.mediana_basileia, name="Mediana do segmento",
                    mode="lines", line=dict(color=CINZA, dash="dash"))
    fig.update_yaxes(tickformat=".0%")
    st.plotly_chart(estilo_grafico(fig), width="stretch")
with col_b:
    st.subheader("Lucro líquido por trimestre")
    cores = [LARANJA if v >= 0 else PRETO for v in h.lucro_liquido_trim.fillna(0)]
    fig = go.Figure(go.Bar(x=h.data_base, y=h.lucro_liquido_trim / 1e6, marker_color=cores,
                           name="Lucro do trimestre"))
    fig.update_yaxes(title_text="R$ milhões")
    st.plotly_chart(estilo_grafico(fig), width="stretch")

st.subheader("Histórico")
cols = {"anomes": "Data-base", "ativo_total": "Ativo", "patrimonio_liquido": "PL",
        "carteira_credito": "Carteira de crédito", "lucro_liquido_trim": "Lucro do trimestre",
        "indice_basileia": "Basileia", "roe_12m": "ROE 12m", "pl_sobre_ativo": "PL / Ativo"}
t = h[list(cols)].sort_values("anomes", ascending=False).copy()
t["anomes"] = t["anomes"].map(rotulo_data)
for c in ["ativo_total", "patrimonio_liquido", "carteira_credito", "lucro_liquido_trim"]:
    t[c] = t[c].map(fmt_brl)
for c in ["indice_basileia", "roe_12m", "pl_sobre_ativo"]:
    t[c] = t[c].map(fmt_pct)
st.dataframe(t.rename(columns=cols), hide_index=True, width="stretch")
hist = tabela_numerica(h.sort_values("anomes", ascending=False),
                       ["anomes", "nome", "cnpj_ip_lider", "lucro_liquido_trim"]
                       + [c for c in INDICADORES if c in h])
st.download_button("Baixar histórico (CSV)", csv_excel(hist.rename(
                   columns={"lucro_liquido_trim": "Lucro do trimestre"})),
                   file_name=f"ficha_{atual.cnpj_ip_lider}.csv", mime="text/csv")

rodape()
