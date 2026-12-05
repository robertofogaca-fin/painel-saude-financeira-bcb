"""Ranking por qualquer indicador em uma data-base."""
import streamlit as st

from dados import (GLOSSARIO, GRUPOS, INDICADORES, SO_IPS, carregar, carregar_sistema, csv_excel,
                   fmt, rodape, rotulo_data, tabela_numerica)

st.set_page_config(page_title="Ranking · RF Analytics", page_icon="📊", layout="wide")
ind, seg = carregar()
sistema = carregar_sistema()

st.title("Ranking")
PAINEL_IP = "IPs (conglomerados liderados por IP)"
opcoes = [PAINEL_IP] + ([g for g in GRUPOS if g in set(sistema[1]["grupo"])] if sistema else [])
visao = st.selectbox("Segmento", opcoes,
                     help="O primeiro é o universo do painel das IPs; os demais vêm da visão de "
                          "todo o sistema, agrupada pelo tipo da instituição líder.")
if visao != PAINEL_IP:
    ind = sistema[0] if visao == "Todo o sistema" else sistema[0][sistema[0]["grupo"] == visao]
opcoes_ind = [c for c in INDICADORES if visao == PAINEL_IP or c not in SO_IPS]
c1, c2, c3 = st.columns([1, 2, 2])
anomes = c1.selectbox("Data-base", sorted(ind["anomes"].unique(), reverse=True), format_func=rotulo_data)
indicador = c2.selectbox("Ordenar por", opcoes_ind, format_func=lambda c: INDICADORES[c][0])
ativo_min = c3.select_slider("Ativo mínimo", options=[0, 1e8, 1e9, 1e10],
                             format_func=lambda v: {0: "Todos", 1e8: "R$ 100 mi", 1e9: "R$ 1 bi",
                                                    1e10: "R$ 10 bi"}[v], value=1e8)
c4, c5 = st.columns([3, 2])
portes = c4.multiselect("Porte (segmento prudencial)", ["S1", "S2", "S3", "S4", "S5"],
                        placeholder="Todos")
ocultar = c5.checkbox("Ocultar Basileia não comparável (acima de 100%)", value=True)
st.caption(f"**{INDICADORES[indicador][0]}:** {GLOSSARIO[indicador]}")

rotulo, tipo, maior_melhor = INDICADORES[indicador]
d = ind[(ind["anomes"] == anomes) & (ind["ativo_total"] >= ativo_min)].copy()
if ocultar:
    d = d[~d["basileia_nao_comparavel"]]
if portes:
    d = d[d["segmento_prudencial"].isin(portes)]
d = d.dropna(subset=[indicador]).sort_values(indicador, ascending=not maior_melhor)
d.insert(0, "Posição", range(1, len(d) + 1))
d["segmento_prudencial"] = d["segmento_prudencial"].fillna("–")

colunas = ["Posição", "nome", "segmento_prudencial", "ativo_total", "indice_basileia", "roe_12m",
           "pl_sobre_ativo", "custo_operacional_sobre_ativo_12m", "cresc_ativo_12m"]
if indicador not in colunas:
    colunas.append(indicador)
if visao == "Todo o sistema":
    colunas.insert(2, "grupo")
download = tabela_numerica(d.assign(anomes=anomes), ["anomes"] + colunas[:2] + ["cnpj_ip_lider"] + colunas[2:])
tabela = d[colunas].copy()
for c in [c for c in colunas if c in INDICADORES]:
    tabela[c] = tabela[c].map(lambda v, t=INDICADORES[c][1]: fmt(v, t))
tabela = tabela.rename(columns={c: INDICADORES[c][0] for c in colunas if c in INDICADORES}
                       | {"nome": "Instituição", "segmento_prudencial": "Porte", "grupo": "Segmento"})

st.caption(f"{len(d)} instituições · ordenado por **{rotulo}** "
           f"({'maior' if maior_melhor else 'menor'} é melhor)")
st.dataframe(tabela, hide_index=True, width="stretch", height=600)
st.download_button("Baixar ranking (CSV)", csv_excel(download),
                   file_name=f"ranking_{indicador}_{anomes}.csv", mime="text/csv")

rodape()
