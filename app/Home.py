"""Página inicial: visão geral do segmento de instituições de pagamento."""
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dados import (GLOSSARIO, INDICADORES, LARANJA, PRETO, CINZA, carregar, estilo_grafico,
                   fmt_brl, fmt_pct, rodape, rotulo_data)

st.set_page_config(page_title="Saúde Financeira das IPs · RF Analytics", page_icon="📊",
                   layout="wide")

ind, seg = carregar()
datas = sorted(ind["anomes"].unique(), reverse=True)

st.title("Saúde financeira das instituições de pagamento")
st.markdown("Solidez, rentabilidade e crescimento dos **conglomerados liderados por "
            "instituições de pagamento** reguladas pelo Banco Central, com dados públicos do IF.data.")

anomes = st.selectbox("Data-base", datas, format_func=rotulo_data)
s = seg.set_index("anomes").loc[anomes]
d = ind[ind["anomes"] == anomes]

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Conglomerados", f"{int(s.n_conglomerados)}")
c2.metric("Ativo total do segmento", fmt_brl(s.ativo_total_segmento))
c3.metric("Basileia (mediana)", fmt_pct(s.mediana_basileia))
c4.metric("ROE 12m (mediana)", fmt_pct(s.mediana_roe_12m))
c5.metric("Com prejuízo em 12m", f"{int(s.n_com_prejuizo_12m)}")

st.subheader("Evolução das medianas do segmento")
serie = seg.sort_values("anomes")
fig = go.Figure()
fig.add_scatter(x=serie.data_base, y=serie.mediana_basileia, name="Basileia",
                mode="lines+markers", line=dict(color=LARANJA, width=3))
fig.add_scatter(x=serie.data_base, y=serie.mediana_roe_12m, name="ROE 12m",
                mode="lines+markers", line=dict(color=PRETO, width=3))
fig.add_scatter(x=serie.data_base, y=serie.mediana_pl_sobre_ativo, name="PL / Ativo",
                mode="lines+markers", line=dict(color=CINZA, width=2, dash="dot"))
fig.update_yaxes(tickformat=".0%")
st.plotly_chart(estilo_grafico(fig), width="stretch")

col_a, col_b = st.columns(2)
with col_a:
    st.subheader("10 maiores por ativo")
    top = d.nlargest(10, "ativo_total").sort_values("ativo_total")
    top = top.assign(ativo_bi=top["ativo_total"] / 1e9)
    fig = px.bar(top, x="ativo_bi", y="nome", orientation="h",
                 color_discrete_sequence=[LARANJA],
                 labels={"ativo_bi": "Ativo total (R$ bilhões)", "nome": ""})
    st.plotly_chart(estilo_grafico(fig), width="stretch")
with col_b:
    st.subheader("Concentração do segmento")
    total = d["ativo_total"].sum()
    top5 = d.nlargest(5, "ativo_total")["ativo_total"].sum()
    st.metric("Participação dos 5 maiores no ativo", fmt_pct(top5 / total))
    st.markdown(
        f"- **{int(d['alerta_pl_negativo'].sum())}** conglomerados com patrimônio líquido negativo\n"
        f"- **{int(d['alerta_basileia_3_quedas'].sum())}** com Basileia em queda por 3 trimestres seguidos\n"
        f"- **{int(d['basileia_nao_comparavel'].sum())}** com Basileia acima de 100% "
        "(ativo ponderado pelo risco muito pequeno, não comparável)"
    )
    st.caption("Use o menu lateral para comparar instituições, ver o ranking ou abrir a ficha de cada uma.")

st.subheader("Saldo de contas pré-pagas")
st.caption("Saldo que os clientes mantêm nas contas de pagamento pré-pagas das IPs (conta COSIF "
           "4193000009, no Passivo). Pela Resolução BCB 80/2021, esse saldo precisa estar aplicado "
           "em títulos públicos federais ou depositado no Banco Central.")
if "conta_pagamento_prepaga" in d and d["conta_pagamento_prepaga"].notna().any():
    cp = d[d["conta_pagamento_prepaga"] > 0]
    total_cp = cp["conta_pagamento_prepaga"].sum()
    m1, m2, m3 = st.columns(3)
    m1.metric("Saldo em contas pré-pagas", fmt_brl(total_cp))
    m2.metric("IPs com saldo em contas pré-pagas", f"{len(cp)} de {len(d)}")
    m3.metric("Participação da maior", fmt_pct(cp["conta_pagamento_prepaga"].max() / total_cp))
    g1, g2 = st.columns(2)
    with g1:
        top_cp = cp.nlargest(10, "conta_pagamento_prepaga").sort_values("conta_pagamento_prepaga")
        fig = px.bar(top_cp.assign(bi=top_cp["conta_pagamento_prepaga"] / 1e9), x="bi", y="nome",
                     orientation="h", color_discrete_sequence=[LARANJA],
                     labels={"bi": "Saldo em contas pré-pagas (R$ bilhões)", "nome": ""})
        st.plotly_chart(estilo_grafico(fig), width="stretch")
    with g2:
        ev = seg.dropna(subset=["conta_pagamento_segmento"]).sort_values("anomes")
        fig = go.Figure()
        fig.add_bar(x=ev.data_base, y=ev.conta_pagamento_segmento / 1e9, marker_color=LARANJA,
                    name="Saldo em contas pré-pagas")
        fig.update_yaxes(title_text="R$ bilhões")
        fig.update_xaxes(tickvals=ev.data_base, ticktext=ev.data_base.dt.strftime("%m/%Y"))
        st.plotly_chart(estilo_grafico(fig), width="stretch")
else:
    st.info("Disponível a partir da data-base 03/2025.")

st.subheader("Cobertura do saldo de contas pré-pagas")
st.caption("Pela Resolução BCB 80/2021, o saldo das contas pré-pagas precisa estar depositado no "
           "Banco Central ou aplicado em títulos públicos federais. O painel lê o balancete COSIF "
           "individual da IP líder e mostra uma faixa: a **cobertura mínima** usa só as contas "
           "específicas da norma (depósito de moeda eletrônica no BCB e títulos vinculados); a "
           "**máxima** soma a Conta PI e as compromissadas, que a norma também admite, mas que o "
           "balancete não separa do restante da liquidez da IP.")
cob = d[d["prepago_ip"] > 0] if "prepago_ip" in d else d.iloc[0:0]
if len(cob):
    abaixo = cob[cob["alerta_cobertura"].astype("boolean").fillna(False)]
    so_ampliada = cob[(cob["cobertura_min"] < 1) & (cob["cobertura_max"] >= 0.95)]
    k1, k2, k3 = st.columns(3)
    k1.metric("Mínima de 100% ou mais", f"{int((cob['cobertura_min'] >= 1).sum())} de {len(cob)}")
    k2.metric("95% ou mais só na leitura máxima", f"{len(so_ampliada)}")
    k3.metric("Abaixo de 95% até na máxima", f"{len(abaixo)}")
    TETO = 2.0   # a Conta PI também guarda a liquidez do Pix: acima de 200% o gráfico corta
    top = cob.nlargest(10, "prepago_ip").sort_values("prepago_ip")
    fig = go.Figure()
    fig.add_bar(y=top["nome"], x=top["cobertura_max"].clip(upper=TETO) - top["cobertura_min"].clip(upper=TETO),
                base=top["cobertura_min"].clip(upper=TETO), orientation="h", marker_color=LARANJA,
                name="Faixa de cobertura", customdata=top[["cobertura_min", "cobertura_max"]],
                hovertemplate="%{y}<br>mínima %{customdata[0]:.0%} · máxima %{customdata[1]:.0%}"
                              "<extra></extra>")
    fig.add_scatter(y=top["nome"], x=top["cobertura_min"].clip(upper=TETO), mode="markers",
                    marker=dict(color=PRETO, size=9), name="Cobertura mínima", hoverinfo="skip")
    fig.add_vline(x=1, line_dash="dash", line_color=CINZA)
    fig.update_xaxes(tickformat=".0%", range=[0, TETO * 1.02], title_text="Cobertura do saldo pré-pago")
    st.markdown("**As 10 IPs com maior saldo pré-pago**")
    st.plotly_chart(estilo_grafico(fig, 380), width="stretch")
    st.caption("Barras cortadas em 200%. A linha tracejada marca 100%. O alerta só aparece abaixo de 95% "
               "na leitura máxima: a folga absorve o descompasso entre o saldo do último dia do "
               "mês e a alocação dos recursos.")
    if len(abaixo):
        with st.expander(f"IPs com cobertura abaixo de 95% até na leitura máxima ({len(abaixo)})"):
            tab = abaixo.sort_values("prepago_ip", ascending=False)
            st.dataframe(pd.DataFrame({
                "IP": tab["nome"],
                "Saldo pré-pago": tab["prepago_ip"].map(fmt_brl),
                "Cobertura mínima": tab["cobertura_min"].map(fmt_pct),
                "Cobertura máxima": tab["cobertura_max"].map(fmt_pct),
            }), hide_index=True, width="stretch")
            st.caption("Leitura do balancete, não verificação de cumprimento da norma: a IP pode "
                       "usar contas que o balancete no nível publicado não identifica, e o saldo é "
                       "do último dia do mês.")
else:
    st.info("Cobertura disponível a partir da data-base 03/2025. Antes disso, o balancete que o "
            "BCB publica não separa essas contas. Em datas mais recentes, o balancete do trimestre "
            "pode ainda não ter sido publicado.")

st.subheader("Alertas ao longo do tempo")
ALERTAS = {"alerta_prejuizo_12m": ("Prejuízo em 12 meses", LARANJA),
           "alerta_basileia_3_quedas": ("Basileia em queda por 3 trimestres", PRETO),
           "alerta_pl_negativo": ("Patrimônio líquido negativo", CINZA)}
# o prejuízo de 12 meses só existe a partir do 4º trimestre da série
validas = ind.groupby("anomes")["lucro_12m"].transform(lambda s: s.notna().any())
evol = (ind[validas].groupby("data_base")[list(ALERTAS)].sum().reset_index())
fig = go.Figure()
for col, (rot, cor) in ALERTAS.items():
    fig.add_scatter(x=evol.data_base, y=evol[col], name=rot, mode="lines+markers",
                    line=dict(color=cor, width=3 if col == "alerta_prejuizo_12m" else 2))
fig.update_yaxes(title_text="Conglomerados")
fig.update_xaxes(tickvals=evol.data_base, ticktext=evol.data_base.dt.strftime("%m/%Y"))
st.plotly_chart(estilo_grafico(fig, 340), width="stretch")

anteriores = [a for a in datas if a < anomes]
if anteriores:
    ant = anteriores[0]
    lista = lambda am: set(ind[(ind.anomes == am) & ind.alerta_prejuizo_12m]["nome"])  # noqa: E731
    entraram, sairam = sorted(lista(anomes) - lista(ant)), sorted(lista(ant) - lista(anomes))
    with st.expander(f"Prejuízo em 12 meses: quem entrou e quem saiu da lista "
                     f"({rotulo_data(ant)} → {rotulo_data(anomes)})"):
        e, s_ = st.columns(2)
        e.markdown(f"**Entraram ({len(entraram)})**\n\n" + ("\n".join(f"- {n}" for n in entraram) or "Nenhuma"))
        s_.markdown(f"**Saíram ({len(sairam)})**\n\n" + ("\n".join(f"- {n}" for n in sairam) or "Nenhuma"))
        st.caption("Sair da lista pode significar lucro nos últimos 12 meses ou que a instituição "
                   "deixou o universo do painel.")

with st.expander("Glossário dos indicadores"):
    st.markdown("\n".join(f"- **{INDICADORES[c][0]}:** {txt}" for c, txt in GLOSSARIO.items()))

with st.expander("Metodologia"):
    st.markdown("""
- **Universo:** instituições de pagamento autorizadas e ativas que **lideram o próprio conglomerado prudencial**.
  IPs que fazem parte de grupos bancários ficam de fora, porque o Basileia delas é o do banco.
- **Visão:** conglomerado prudencial (IF.data, TipoInstituicao = 1), a mesma do Índice de Basileia.
- **Lucro e despesas:** o IF.data publica valores acumulados no semestre; o painel converte em trimestre
  e soma os 4 últimos para os indicadores de 12 meses.
- **ROE e ROA 12m:** lucro de 12 meses dividido pela média entre o saldo atual e o de 12 meses antes.
- **Medianas:** usadas no lugar da média para não serem distorcidas por valores extremos.
- **COSIF 2.0 (2025):** contas que mudaram de nome foram unificadas para manter a série comparável.
- **Cobertura do saldo pré-pago:** balancete COSIF individual (documento 4010) da IP líder, publicado pelo
  BCB em Balancetes e Balanços Patrimoniais. O saldo pré-pago desse balancete é o da IP, e não o do
  conglomerado, por isso pode diferir do saldo da seção anterior.
""")

rodape()
