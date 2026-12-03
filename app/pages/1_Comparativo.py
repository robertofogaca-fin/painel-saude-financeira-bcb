"""Comparar até 5 conglomerados ao longo do tempo."""
import plotly.express as px
import streamlit as st

from dados import (GLOSSARIO, INDICADORES, PALETA, carregar, csv_excel, estilo_grafico, fmt,
                   rodape, rotulo_data, tabela_numerica)

st.set_page_config(page_title="Comparativo · RF Analytics", page_icon="📊", layout="wide")
ind, seg = carregar()

st.title("Comparativo")
ultima = ind["anomes"].max()
padrao = ind[ind["anomes"] == ultima].nlargest(5, "ativo_total")["nome"].tolist()
nomes = sorted(ind["nome"].unique())

escolhidos = st.multiselect("Instituições (até 5)", nomes, default=padrao, max_selections=5)
indicador = st.selectbox("Indicador", list(INDICADORES), format_func=lambda c: INDICADORES[c][0])
rotulo, tipo, _ = INDICADORES[indicador]
st.caption(f"**{rotulo}:** {GLOSSARIO[indicador]}")
mostrar_mediana = st.checkbox("Mostrar mediana do segmento", value=True)

if not escolhidos:
    st.info("Escolha pelo menos uma instituição.")
    st.stop()

dados = ind[ind["nome"].isin(escolhidos)].sort_values("anomes")
fig = px.line(dados, x="data_base", y=indicador, color="nome", markers=True,
              color_discrete_sequence=PALETA, labels={"data_base": "", indicador: rotulo, "nome": ""})
if mostrar_mediana:
    med = ind.groupby("data_base", as_index=False)[indicador].median()
    fig.add_scatter(x=med["data_base"], y=med[indicador], name="Mediana do segmento",
                    mode="lines", line=dict(color="#A6A6A6", dash="dash"))
if tipo == "pct":
    fig.update_yaxes(tickformat=".0%")
st.plotly_chart(estilo_grafico(fig, 450), width="stretch")

st.subheader(f"Últimos valores ({rotulo_data(ultima)})")
tabela = (ind[(ind["anomes"] == ultima) & ind["nome"].isin(escolhidos)]
          .set_index("nome")[["ativo_total", "indice_basileia", "roe_12m", "pl_sobre_ativo",
                              "custo_operacional_sobre_ativo_12m"]])
tabela = tabela.apply(lambda col: col.map(lambda v: fmt(v, INDICADORES[col.name][1])))
tabela.columns = [INDICADORES[c][0] for c in tabela.columns]
tabela.index.name = "Instituição"
st.dataframe(tabela, width="stretch")

serie = tabela_numerica(dados, ["anomes", "nome", indicador])
if mostrar_mediana:
    serie = serie.merge(tabela_numerica(med.assign(anomes=med["data_base"].dt.year * 100
                                                   + med["data_base"].dt.month),
                                        ["anomes", indicador])
                        .rename(columns={rotulo: "Mediana do segmento"}), on="Data-base", how="left")
st.download_button("Baixar série histórica (CSV)", csv_excel(serie),
                   file_name=f"comparativo_{indicador}.csv", mime="text/csv")

rodape()
