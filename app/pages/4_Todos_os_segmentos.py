"""Todo o sistema financeiro, por grupo do líder do conglomerado: bancos, cooperativas,
IPs, SCDs e SEPs, financeiras, corretoras e distribuidoras."""
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dados import (CINZA, GRUPOS, LARANJA, PRETO, carregar_sistema, estilo_grafico, fmt_brl,
                   fmt_pct, rodape, rotulo_data)

st.set_page_config(page_title="Todos os segmentos · RF Analytics", page_icon="📊", layout="wide")

st.title("Todos os segmentos do sistema financeiro")
st.markdown("Conglomerados prudenciais e instituições independentes reguladas pelo Banco Central, "
            "agrupados pelo **tipo da instituição líder**: bancos, cooperativas, instituições de "
            "pagamento, SCDs e SEPs, financeiras, corretoras e distribuidoras.")

dados = carregar_sistema()
if dados is None:
    st.info("Os dados de todo o sistema ainda não foram gerados. Rode `python src/load_duckdb.py`.")
    st.stop()
sis, grp = dados

c1, c2 = st.columns([1, 2])
datas = sorted(sis["anomes"].unique(), reverse=True)
anomes = c1.selectbox("Data-base", datas, format_func=rotulo_data)
grupos = [g for g in GRUPOS if g in set(grp["grupo"])]
grupo = c2.selectbox("Segmento", grupos)

g = grp[(grp["anomes"] == anomes)].set_index("grupo")
linha = g.loc[grupo]
d = sis[sis["anomes"] == anomes]
if grupo != "Todo o sistema":
    d = d[d["grupo"] == grupo]

k = st.columns(5)
k[0].metric("Conglomerados", f"{int(linha.n_conglomerados)}")
k[1].metric("Ativo total", fmt_brl(linha.ativo_total_grupo))
k[2].metric("Basileia (mediana)", fmt_pct(linha.mediana_basileia))
k[3].metric("ROE 12m (mediana)", fmt_pct(linha.mediana_roe_12m))
k[4].metric("Com prejuízo em 12m", f"{int(linha.n_com_prejuizo_12m)}")

st.subheader(f"Comparativo entre segmentos em {rotulo_data(anomes)}")
total = g.loc["Todo o sistema", "ativo_total_grupo"]
comp = g.reindex([x for x in grupos if x in g.index])
st.dataframe(pd.DataFrame({
    "Segmento": comp.index,
    "Conglomerados": comp["n_conglomerados"].astype(int),
    "Ativo total": comp["ativo_total_grupo"].map(fmt_brl),
    "% do ativo do sistema": (comp["ativo_total_grupo"] / total).map(fmt_pct),
    "Basileia (mediana)": comp["mediana_basileia"].map(fmt_pct),
    "ROE 12m (mediana)": comp["mediana_roe_12m"].map(fmt_pct),
    "5 maiores no ativo": comp["participacao_top5"].map(fmt_pct),
    "Com prejuízo 12m": comp["n_com_prejuizo_12m"].astype(int),
}), hide_index=True, width="stretch")
st.caption("Medianas calculadas dentro de cada segmento, para que poucas instituições muito "
           "grandes ou muito pequenas não distorçam a comparação.")

col_a, col_b = st.columns(2)
with col_a:
    st.subheader("Evolução das medianas")
    serie = grp[grp["grupo"] == grupo].sort_values("anomes")
    fig = go.Figure()
    fig.add_scatter(x=serie.data_base, y=serie.mediana_basileia, name="Basileia",
                    mode="lines+markers", line=dict(color=LARANJA, width=3))
    fig.add_scatter(x=serie.data_base, y=serie.mediana_roe_12m, name="ROE 12m",
                    mode="lines+markers", line=dict(color=PRETO, width=3))
    fig.add_scatter(x=serie.data_base, y=serie.mediana_pl_sobre_ativo, name="PL / Ativo",
                    mode="lines+markers", line=dict(color=CINZA, width=2, dash="dot"))
    fig.update_yaxes(tickformat=".0%")
    st.plotly_chart(estilo_grafico(fig), width="stretch")
with col_b:
    st.subheader("10 maiores por ativo")
    top = d.nlargest(10, "ativo_total").sort_values("ativo_total")
    fig = px.bar(top.assign(ativo_bi=top["ativo_total"] / 1e9), x="ativo_bi", y="nome",
                 orientation="h", color_discrete_sequence=[LARANJA],
                 labels={"ativo_bi": "Ativo total (R$ bilhões)", "nome": ""})
    st.plotly_chart(estilo_grafico(fig), width="stretch")

col_c, col_d = st.columns(2)
with col_c:
    st.subheader("Ativo total por segmento")
    ev = grp[grp["grupo"] != "Todo o sistema"].sort_values("anomes")
    fig = px.area(ev.assign(bi=ev["ativo_total_grupo"] / 1e9), x="data_base", y="bi", color="grupo",
                  labels={"bi": "R$ bilhões", "data_base": "", "grupo": ""},
                  category_orders={"grupo": grupos})
    st.plotly_chart(estilo_grafico(fig), width="stretch")
with col_d:
    st.subheader("Concentração e alertas")
    st.metric("Participação dos 5 maiores no ativo do segmento", fmt_pct(linha.participacao_top5))
    st.markdown(
        f"- **{int(linha.n_pl_negativo)}** com patrimônio líquido negativo\n"
        f"- **{int(linha.n_basileia_3_quedas)}** com Basileia em queda por 3 trimestres seguidos\n"
        f"- **{int(linha.n_com_prejuizo_12m)}** com prejuízo nos últimos 12 meses"
    )
    st.caption("A lista completa, com filtro por segmento e porte, está no Ranking.")

with st.expander("Como os segmentos são definidos"):
    st.markdown("""
- **Unidade:** conglomerado prudencial ou instituição independente (IF.data, tipo 1009), a mesma
  visão do Índice de Basileia.
- **Segmento:** tipo da instituição **líder** do conglomerado, informado pelo IF.data.
  **Bancos:** bancos comerciais, múltiplos, de investimento, de câmbio e de desenvolvimento, BB, Caixa,
  BNDES e filiais de bancos estrangeiros. **Cooperativas:** singulares e centrais. **SCDs e SEPs:**
  sociedades de crédito direto e de empréstimo entre pessoas. **Financeiras:** sociedades de crédito,
  financiamento e investimento. **Corretoras e distribuidoras:** de títulos e valores mobiliários e de
  câmbio. **Outras:** agências de fomento, SCMs, arrendamento, companhias hipotecárias e APE.
- **Instituições de pagamento:** inclui os conglomerados do painel principal (liderados por IP).
""")

rodape()
