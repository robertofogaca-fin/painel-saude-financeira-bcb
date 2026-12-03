"""Ranking por qualquer indicador em uma data-base."""
import streamlit as st

from dados import (GLOSSARIO, INDICADORES, carregar, csv_excel, fmt, rodape, rotulo_data,
                   tabela_numerica)

st.set_page_config(page_title="Ranking · RF Analytics", page_icon="📊", layout="wide")
ind, seg = carregar()

st.title("Ranking")
c1, c2, c3 = st.columns([1, 2, 2])
anomes = c1.selectbox("Data-base", sorted(ind["anomes"].unique(), reverse=True), format_func=rotulo_data)
indicador = c2.selectbox("Ordenar por", list(INDICADORES), format_func=lambda c: INDICADORES[c][0])
ativo_min = c3.select_slider("Ativo mínimo", options=[0, 1e8, 1e9, 1e10],
                             format_func=lambda v: {0: "Todos", 1e8: "R$ 100 mi", 1e9: "R$ 1 bi",
                                                    1e10: "R$ 10 bi"}[v], value=1e8)
ocultar = st.checkbox("Ocultar Basileia não comparável (acima de 100%)", value=True)
st.caption(f"**{INDICADORES[indicador][0]}:** {GLOSSARIO[indicador]}")

rotulo, tipo, maior_melhor = INDICADORES[indicador]
d = ind[(ind["anomes"] == anomes) & (ind["ativo_total"] >= ativo_min)].copy()
if ocultar:
    d = d[~d["basileia_nao_comparavel"]]
d = d.dropna(subset=[indicador]).sort_values(indicador, ascending=not maior_melhor)
d.insert(0, "Posição", range(1, len(d) + 1))
d["segmento_prudencial"] = d["segmento_prudencial"].fillna("–")

colunas = ["Posição", "nome", "segmento_prudencial", "ativo_total", "indice_basileia", "roe_12m",
           "pl_sobre_ativo", "custo_operacional_sobre_ativo_12m", "cresc_ativo_12m"]
if indicador not in colunas:
    colunas.append(indicador)
download = tabela_numerica(d.assign(anomes=anomes), ["anomes"] + colunas[:2] + ["cnpj_ip_lider"] + colunas[2:])
tabela = d[colunas].copy()
for c in colunas[3:]:
    tabela[c] = tabela[c].map(lambda v, t=INDICADORES[c][1]: fmt(v, t))
tabela = tabela.rename(columns={c: INDICADORES[c][0] for c in colunas if c in INDICADORES}
                       | {"nome": "Instituição", "segmento_prudencial": "Segmento"})

st.caption(f"{len(d)} instituições · ordenado por **{rotulo}** "
           f"({'maior' if maior_melhor else 'menor'} é melhor)")
st.dataframe(tabela, hide_index=True, width="stretch", height=600)
st.download_button("Baixar ranking (CSV)", csv_excel(download),
                   file_name=f"ranking_{indicador}_{anomes}.csv", mime="text/csv")

rodape()
