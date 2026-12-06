"""Instituições com prejuízo e instituições com Índice de Basileia em queda: duas visões
separadas, mais o cruzamento das duas."""
import plotly.graph_objects as go
import streamlit as st

from alertas import PREJUIZO, QUEDA, evolucao, marcar
from dados import (CINZA, GRUPOS, LARANJA, PRETO, carregar, carregar_sistema, csv_excel,
                   estilo_grafico, fmt_brl, fmt_pct, grafico_lucro_trimestral, rodape, rotulo_data,
                   rotulo_tri)

st.set_page_config(page_title="Prejuízo e Basileia · RF Analytics", page_icon="📊", layout="wide")
ind, _ = carregar()
sistema = carregar_sistema()

st.title("Prejuízo e Basileia em queda")
st.caption("Duas listas independentes: quem está com prejuízo e quem está perdendo capital frente "
           "ao risco. A terceira aba mostra quem aparece nas duas. São sinais para olhar mais de "
           "perto, não uma avaliação de risco.")

PAINEL_IP = "IPs (conglomerados liderados por IP)"
opcoes = [PAINEL_IP] + ([g for g in GRUPOS if g in set(sistema[1]["grupo"])] if sistema else [])
c1, c2, c3 = st.columns([2, 2, 2])
visao = c1.selectbox("Segmento", opcoes)
if visao != PAINEL_IP:
    ind = sistema[0] if visao == "Todo o sistema" else sistema[0][sistema[0]["grupo"] == visao]
prejuizo = c2.radio("Prejuízo", list(PREJUIZO), format_func=lambda k: PREJUIZO[k][0])
queda = c3.radio("Basileia em queda", list(QUEDA), format_func=lambda k: QUEDA[k][0])

c4, c5, c6 = st.columns([2, 2, 2])
queda_min = c4.slider("Queda mínima do Basileia (p.p.)", 0.0, 5.0, 0.0, 0.5,
                      disabled=queda == "3q",
                      help="Ignora oscilações pequenas. Não vale para '3 quedas seguidas'.")
ativo_min = c5.select_slider("Ativo mínimo", options=[0, 1e8, 1e9, 1e10],
                             format_func=lambda v: {0: "Todos", 1e8: "R$ 100 mi", 1e9: "R$ 1 bi",
                                                    1e10: "R$ 10 bi"}[v], value=1e8)
ocultar = c6.checkbox("Ocultar Basileia não comparável (acima de 100%)", value=True)

d = marcar(ind, prejuizo, queda, queda_min)
d = d[d["ativo_total"] >= ativo_min]
if ocultar:
    d = d[~d["basileia_nao_comparavel"]]

anomes = st.selectbox("Data-base", sorted(d["anomes"].unique(), reverse=True), format_func=rotulo_data)
u = d[d["anomes"] == anomes]
m1, m2, m3, m4 = st.columns(4)
m1.metric("Instituições no recorte", f"{len(u)}")
m2.metric(PREJUIZO[prejuizo][0], f"{int(u['tem_prejuizo'].sum())}")
m3.metric(f"Basileia: {QUEDA[queda][0].lower()}", f"{int(u['basileia_em_queda'].sum())}")
m4.metric("As duas coisas", f"{int(u['prejuizo_e_queda'].sum())}")


def pp(v):
    return "–" if v != v else f"{v * 100:+.1f} p.p.".replace(".", ",")


def mostrar_lista(alvo, colunas: dict, ordem: str, crescente: bool, chave: str):
    """Tabela formatada, download em CSV e a trajetória de uma instituição escolhida."""
    if alvo.empty:
        st.info("Nenhuma instituição atende ao critério neste recorte.")
        return
    alvo = alvo.sort_values(ordem, ascending=crescente)
    tab = alvo.assign(
        porte=alvo["segmento_prudencial"].fillna("–"),
        ativo=alvo["ativo_total"].map(fmt_brl),
        lucro_12m_f=alvo["lucro_12m"].map(fmt_brl),
        lucro_tri_f=alvo["lucro_liquido_trim"].map(fmt_brl),
        seguidos=alvo["tri_seguidos_prejuizo"].map(lambda n: f"{n}" if n else "–"),
        bas=alvo["indice_basileia"].map(fmt_pct),
        bas_t1=alvo["basileia_t1"].map(fmt_pct),
        bas_a1=alvo["basileia_a1"].map(fmt_pct),
        var_tri=alvo["var_basileia_tri"].map(pp),
        var_12m=alvo["var_basileia_12m"].map(pp),
        tres=alvo["alerta_basileia_3_quedas"].map({True: "sim", False: ""}),
    )
    if visao == "Todo o sistema":
        colunas = {"nome": "Instituição", "grupo": "Segmento"} | {k: v for k, v in colunas.items() if k != "nome"}
    st.dataframe(tab[list(colunas)].rename(columns=colunas), hide_index=True, width="stretch",
                 height=min(600, 38 + 35 * len(tab)))
    numerica = alvo[["anomes", "nome", "cnpj_ip_lider", "grupo", "segmento_prudencial", "ativo_total",
                     "lucro_12m", "lucro_liquido_trim", "tri_seguidos_prejuizo", "basileia_a1",
                     "basileia_t1", "indice_basileia", "var_basileia_tri", "var_basileia_12m",
                     "alerta_basileia_3_quedas"]].copy()
    numerica["anomes"] = numerica["anomes"].map(rotulo_data)
    numerica = numerica.rename(columns={
        "anomes": "Data-base", "nome": "Instituição", "cnpj_ip_lider": "CNPJ da IP líder",
        "grupo": "Segmento", "segmento_prudencial": "Porte", "ativo_total": "Ativo total",
        "lucro_12m": "Lucro/prejuízo 12m", "lucro_liquido_trim": "Lucro/prejuízo do trimestre",
        "tri_seguidos_prejuizo": "Trimestres seguidos com prejuízo",
        "basileia_a1": "Basileia 12m antes", "basileia_t1": "Basileia tri anterior",
        "indice_basileia": "Basileia atual", "var_basileia_tri": "Var. Basileia tri",
        "var_basileia_12m": "Var. Basileia 12m", "alerta_basileia_3_quedas": "3 quedas seguidas"})
    st.download_button("Baixar lista (CSV)", csv_excel(numerica), key=f"csv_{chave}",
                       file_name=f"{chave}_{anomes}.csv", mime="text/csv")

    escolha = st.selectbox("Ver trajetória de", alvo["cod_conglomerado"].tolist(), key=f"sel_{chave}",
                           format_func=dict(zip(alvo["cod_conglomerado"], alvo["nome"])).get)
    h = d[d["cod_conglomerado"] == escolha].sort_values("anomes")
    ca, cb = st.columns(2)
    with ca:
        fig = go.Figure()
        fig.add_scatter(x=[rotulo_tri(a) for a in h["anomes"]], y=h["indice_basileia"],
                        mode="lines+markers", name="Basileia", line=dict(color=LARANJA, width=3))
        fig.update_yaxes(tickformat=".0%")
        fig.update_layout(title="Índice de Basileia")
        st.plotly_chart(estilo_grafico(fig, 340), width="stretch", key=f"bas_{chave}")
    with cb:
        fig, sub = grafico_lucro_trimestral(
            {h["nome"].iloc[-1]: h[["anomes", "lucro_liquido_trim"]].rename(columns={"lucro_liquido_trim": "valor"})})
        fig.update_layout(title="Lucro/prejuízo líquido por trimestre")
        if sub:
            st.caption(sub)
        st.plotly_chart(estilo_grafico(fig, 340), width="stretch", key=f"lucro_{chave}")


col_var = "var_basileia_12m" if queda == "12m" else "var_basileia_tri"
aba_p, aba_b, aba_ambos = st.tabs([f"Com prejuízo ({int(u['tem_prejuizo'].sum())})",
                                   f"Basileia em queda ({int(u['basileia_em_queda'].sum())})",
                                   f"As duas coisas ({int(u['prejuizo_e_queda'].sum())})"])
with aba_p:
    st.caption(f"**Critério:** {PREJUIZO[prejuizo][1]}. Ordenado do maior prejuízo para o menor. "
               "**Tri. seguidos:** quantos trimestres seguidos, até a data-base, com prejuízo no trimestre.")
    mostrar_lista(u[u["tem_prejuizo"]],
                  {"nome": "Instituição", "porte": "Porte", "ativo": "Ativo total",
                   "lucro_12m_f": "Lucro/prejuízo 12m", "lucro_tri_f": "Lucro/prejuízo do trimestre",
                   "seguidos": "Tri. seguidos com prejuízo", "bas": "Basileia atual", "var_12m": "Var. Basileia 12m"},
                  "lucro_12m" if prejuizo == "12m" else "lucro_liquido_trim", True, "prejuizo")
with aba_b:
    st.caption(f"**Critério:** {QUEDA[queda][1]}"
               + (f", por pelo menos {queda_min:.1f} p.p.".replace(".", ",") if queda != "3q" and queda_min else "")
               + ". Ordenado da maior queda para a menor.")
    mostrar_lista(u[u["basileia_em_queda"]],
                  {"nome": "Instituição", "porte": "Porte", "ativo": "Ativo total",
                   "bas_a1": "Basileia 12m antes", "bas_t1": "Basileia tri anterior", "bas": "Basileia atual",
                   "var_tri": "Var. tri", "var_12m": "Var. 12m", "tres": "3 quedas seguidas",
                   "lucro_12m_f": "Lucro/prejuízo 12m"},
                  col_var, True, "basileia")
with aba_ambos:
    st.caption("Instituições que aparecem nas duas listas na mesma data-base.")
    mostrar_lista(u[u["prejuizo_e_queda"]],
                  {"nome": "Instituição", "porte": "Porte", "ativo": "Ativo total",
                   "lucro_12m_f": "Lucro/prejuízo 12m", "lucro_tri_f": "Lucro/prejuízo do trimestre",
                   "seguidos": "Tri. seguidos com prejuízo", "bas_a1": "Basileia 12m antes",
                   "bas": "Basileia atual", "var_tri": "Var. tri", "var_12m": "Var. 12m"},
                  col_var, True, "ambos")

# ---- evolução: quantas instituições entram em cada critério, por data-base
st.subheader("Evolução")
ev = evolucao(d)
fig = go.Figure()
x = [rotulo_tri(a) for a in ev["anomes"]]
# cada série só a partir de quando o histórico permite a comparação
tem_prej = d.loc[d["lucro_12m" if prejuizo == "12m" else "lucro_liquido_trim"].notna(), "anomes"].unique()
col_ref = {"12m": "basileia_a1", "tri": "basileia_t1", "3q": "basileia_t1"}[queda]
tem_bas = d.loc[d[col_ref].notna(), "anomes"].unique()
if queda == "3q":   # precisa de 3 trimestres anteriores
    tem_bas = sorted(tem_bas)[2:]
ev_p, ev_b = ev[ev["anomes"].isin(tem_prej)], ev[ev["anomes"].isin(tem_bas)]
fig.add_scatter(x=[rotulo_tri(a) for a in ev_p["anomes"]], y=ev_p["n_prejuizo"], name="Com prejuízo",
                mode="lines+markers", line=dict(color=PRETO, width=2))
fig.add_scatter(x=[rotulo_tri(a) for a in ev_b["anomes"]], y=ev_b["n_queda"], name="Basileia em queda",
                mode="lines+markers", line=dict(color=LARANJA, width=3))
ev_a = ev_p[ev_p["anomes"].isin(tem_bas)]
fig.add_scatter(x=[rotulo_tri(a) for a in ev_a["anomes"]], y=ev_a["n_ambos"], name="As duas coisas",
                mode="lines+markers", line=dict(color=CINZA, dash="dash"))
fig.update_xaxes(type="category", categoryorder="array", categoryarray=x)
fig.update_yaxes(title_text="instituições", rangemode="tozero")
st.plotly_chart(estilo_grafico(fig), width="stretch")
st.caption("Número de instituições do recorte em cada data-base. Cada linha começa quando o histórico "
           "já permite a comparação (12 meses de lucro, trimestres anteriores de Basileia).")

rodape()
