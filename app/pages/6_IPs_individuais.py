"""IPs na visão individual: cada instituição de pagamento pelo CNPJ, inclusive as que ficam
dentro de grupos de outros segmentos (Getnet, Cielo, Rede...), fora do painel principal."""
import pandas as pd
import streamlit as st

from dados import (carregar_ip_individual, csv_excel, fmt_brl, fmt_pct,
                   nome_curto_ip, ranking_html, rodape, rotulo_data)

st.set_page_config(page_title="IPs individuais · RF Analytics", page_icon="📊", layout="wide")

st.title("Instituições de pagamento: visão individual")
st.markdown("Cada instituição de pagamento autorizada, pelo **CNPJ**, e não pelo conglomerado. "
            "Inclui as IPs que ficam dentro de grupos de outros segmentos, como as adquirentes "
            "de bancos, que o painel principal não mostra porque o Basileia delas é o do banco.")

ip = carregar_ip_individual()
if ip is None:
    st.info("A visão individual ainda não foi gerada. Rode `python src/extract_ifdata.py` e "
            "`python src/load_duckdb.py`.")
    st.stop()

c1, c2 = st.columns([1, 2])
datas = sorted(ip["anomes"].unique(), reverse=True)
anomes = c1.selectbox("Data-base", datas, format_func=rotulo_data)
filtro = c2.radio("Mostrar", ["Todas as IPs", "Só as que lideram o próprio conglomerado",
                              "Só as que estão em grupos de outros segmentos"], horizontal=True)
d = ip[ip["anomes"] == anomes]
if filtro.startswith("Só as que lideram"):
    d = d[d["lidera_conglomerado"]]
elif filtro.startswith("Só as que estão"):
    d = d[~d["lidera_conglomerado"]]

k = st.columns(4)
k[0].metric("IPs", f"{len(d)}")
k[1].metric("Ativo total", fmt_brl(d["ativo_total"].sum()))
k[2].metric("Lucro em 12 meses", fmt_brl(d["lucro_12m"].sum()) if d["lucro_12m"].notna().any() else "–")
k[3].metric("Em grupos de outros segmentos", f"{int((~d['lidera_conglomerado']).sum())}")

col_a, col_b = st.columns(2)
with col_a:
    st.subheader("10 maiores por ativo")
    st.caption("Ativo total em R$ bilhões, % do ativo das IPs mostradas, % acumulado e "
               "crescimento do ativo em 12 meses")
    st.html(ranking_html(d.assign(nome=nome_curto_ip(d["nome"])), rotulo_resto="Outras"))
with col_b:
    st.subheader("10 maiores por lucro em 12 meses")
    lucrativas = d[d["lucro_12m"] > 0]
    if lucrativas.empty:
        st.info("Lucro de 12 meses disponível a partir de 06/2024.")
    else:
        st.caption("Lucro líquido em 12 meses em R$ milhões, % do lucro das IPs lucrativas e "
                   "% acumulado")
        st.html(ranking_html(lucrativas.assign(nome=nome_curto_ip(lucrativas["nome"])),
                             valor="lucro_12m", divisor=1e6, rotulo_resto="Outras lucrativas"))

st.subheader(f"Todas as IPs em {rotulo_data(anomes)}")
tab = d.sort_values("ativo_total", ascending=False)
cob = tab.apply(lambda r: "–" if pd.isna(r.cobertura_min) else
                f"{fmt_pct(r.cobertura_min, 0)} – "
                f"{'acima de 200%' if r.cobertura_max > 2 else fmt_pct(r.cobertura_max, 0)}", axis=1)
st.dataframe(pd.DataFrame({
    "IP": tab["nome"],
    "Conglomerado": tab["nome_conglomerado"],
    "Lidera o conglomerado": tab["lidera_conglomerado"].map({True: "Sim", False: "Não"}),
    "Ativo": tab["ativo_total"].map(fmt_brl),
    "Patrimônio líquido": tab["patrimonio_liquido"].map(fmt_brl),
    "Lucro 12m": tab["lucro_12m"].map(fmt_brl),
    "ROE 12m": tab["roe_12m"].map(fmt_pct),
    "Resultado com transações de pagamento 12m": tab["res_transacoes_pagto_12m"].map(fmt_brl),
    "Conta pré-paga": tab["conta_pagamento_prepaga"].map(fmt_brl),
    "Cobertura (mín.–máx.)": cob,
}), hide_index=True, width="stretch")
st.caption("ROE 12m: lucro dos 4 últimos trimestres sobre o PL médio (data-base e 12 meses antes). "
           "Resultado com transações de pagamento a partir de 12/2025 (DRE no formato do COSIF 2.0). "
           "Cobertura do saldo pré-pago pelo balancete COSIF da própria IP, a partir de 03/2025. "
           "Na visão individual não há Índice de Basileia: ele é apurado no conglomerado.")
st.download_button("Baixar a tabela (CSV)", csv_excel(tab), file_name=f"ips_individuais_{anomes}.csv",
                   mime="text/csv")

rodape()
