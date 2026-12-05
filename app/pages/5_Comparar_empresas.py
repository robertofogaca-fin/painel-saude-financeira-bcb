"""Comparar empresas: balanço e DRE resumidos de até 5 instituições, lado a lado, na visão
individual (cada CNPJ) ou de conglomerado prudencial."""
import pandas as pd
import streamlit as st

from dados import (carregar_demonstrativos, carregar_entidades, csv_excel, estilo_grafico,
                   fmt_pct, grafico_lucro_trimestral, rodape, rotulo_data)

st.set_page_config(page_title="Comparar empresas · RF Analytics", page_icon="📊", layout="wide")
MAX_EMPRESAS = 5
INICIO_DRE = 202503   # DRE no formato do COSIF 2.0

st.title("Comparar empresas")
st.markdown("Balanço e DRE resumidos de até **5 instituições** lado a lado. Cada uma pode entrar "
            "na **visão individual** (a empresa, pelo CNPJ) ou na **de conglomerado** (o grupo "
            "prudencial inteiro). Para comparar adquirentes que estão dentro de bancos, como Getnet "
            "e Cielo, use a visão individual; para os bancos, o conglomerado.")

ent = carregar_entidades()
if ent is None:
    st.info("Os demonstrativos ainda não foram gerados. Rode `python src/extract_ifdata.py` e "
            "`python src/load_duckdb.py`.")
    st.stop()

c1, c2, c3 = st.columns([1, 1, 1])
datas = sorted(ent["anomes"].unique(), reverse=True)
anomes = c1.selectbox("Data-base", datas, format_func=rotulo_data)
periodo = c2.radio("Resultado", ["12 meses", "Trimestre", "Acumulado no semestre"], horizontal=True,
                   help="O IF.data publica o resultado acumulado no semestre. O painel converte para "
                        "trimestre e soma os 4 últimos para os 12 meses.")
formato = c3.radio("Mostrar", ["R$ mil", "R$ milhões", "Análise vertical"], horizontal=True,
                   help="Análise vertical: balanço em % do ativo total; DRE em % das receitas.")

# lista única para todas as datas (nome mais recente de cada empresa): a escolha não se perde
# ao trocar a data-base; quem não tinha balanço na data aparece com "–"
todas = (ent.sort_values("anomes").drop_duplicates(["visao", "cod"], keep="last")
            .sort_values(["nome", "visao"]))
rotulos = todas["rotulo"].tolist()
escolha = st.multiselect(f"Empresas (até {MAX_EMPRESAS}). Digite parte do nome para buscar.",
                         rotulos, max_selections=MAX_EMPRESAS,
                         placeholder="Ex.: getnet · individual, itau · conglomerado")
if not escolha:
    st.info("Escolha de 1 a 5 empresas para comparar.")
    rodape()
    st.stop()

sel = todas.set_index("rotulo").loc[escolha].reset_index()
dem = carregar_demonstrativos(tuple(sel["cod"]))
dem = dem.merge(sel[["visao", "cod", "rotulo"]], on=["visao", "cod"])
col_valor = {"12 meses": "valor_12m", "Trimestre": "valor_trimestre",
             "Acumulado no semestre": "valor"}[periodo]


def quadro(bloco: str, coluna: str) -> pd.DataFrame:
    d = dem[(dem["anomes"] == anomes) & (dem["bloco"] == bloco)]
    q = d.pivot_table(index=["ordem", "item"], columns="rotulo", values=coluna, aggfunc="max")
    return q.reindex(columns=escolha).droplevel("ordem")


def formatar(q: pd.DataFrame, base: pd.Series | None) -> pd.DataFrame:
    if base is not None:
        return (q / base.replace(0, pd.NA)).map(lambda v: fmt_pct(v) if pd.notna(v) else "–")
    divisor, casas = (1e3, 0) if formato == "R$ mil" else (1e6, 1)
    return (q / divisor).map(lambda v: f"{v:,.{casas}f}".replace(",", "X").replace(".", ",")
                             .replace("X", ".") if pd.notna(v) else "–")


# --------------------------------------------------------------------- balanço
st.subheader(f"Balanço resumido em {rotulo_data(anomes)}")
bal = quadro("Balanço", "valor")
vertical = formato == "Análise vertical"
st.dataframe(formatar(bal, bal.loc["Ativo total"] if vertical and "Ativo total" in bal.index else None),
             width="stretch")
st.caption(("Em % do ativo total." if vertical else f"Em {formato}.") +
           " Conta de pagamento pré-paga a partir de 03/2025.")

# --------------------------------------------------------------------- DRE
st.subheader(f"DRE resumida · {periodo.lower()} até {rotulo_data(anomes)}")
RECEITAS = ["Rendas de operações de crédito", "Rendas de títulos e valores mobiliários",
            "Rendas de aplicações interfinanceiras", "Serviços por transações de pagamento",
            "Tarifas bancárias", "Outras rendas de serviços"]
if anomes < INICIO_DRE:
    st.info("A DRE detalhada começa em 03/2025: até 12/2024 o IF.data publicava a DRE no formato "
            "antigo do COSIF, com outras linhas. O balanço vale para toda a série.")
    dre = pd.DataFrame()
else:
    dre = quadro("DRE", col_valor)
    receitas = dre.reindex(RECEITAS).clip(lower=0).sum(min_count=1)
    if dre.notna().any().any():
        st.dataframe(formatar(dre, receitas if vertical else None), width="stretch")
        st.caption(("Em % das receitas (rendas de crédito, títulos e aplicações, serviços de pagamento, "
                    "tarifas e outros serviços)." if vertical else f"Em {formato}.") +
                   " Despesas com sinal negativo.")
        if periodo == "12 meses":
            st.caption("12 meses só a partir de 12/2025, quando a DRE nova completa 4 trimestres.")
    else:
        st.info(f"Sem DRE em {periodo.lower()} para esta data-base. Em 12 meses, a série começa "
                "em 12/2025.")

    # indicadores de 12 meses (ou do período escolhido)
    if not dre.empty and "Lucro líquido" in dre.index:
        lucro = dre.loc["Lucro líquido"]
        pl, ativo = bal.loc["Patrimônio líquido"], bal.loc["Ativo total"]
        custo = -(dre.reindex(["Despesas de pessoal", "Despesas administrativas"]).sum(min_count=1))
        ind = pd.DataFrame({
            "Lucro líquido / PL": (lucro / pl.replace(0, pd.NA)).map(fmt_pct),
            "Lucro líquido / Ativo": (lucro / ativo.replace(0, pd.NA)).map(fmt_pct),
            "Margem líquida (lucro / receitas)": (lucro / receitas.replace(0, pd.NA)).map(fmt_pct),
            "Pessoal + administrativas / receitas": (custo / receitas.replace(0, pd.NA)).map(fmt_pct),
        }).T
        st.markdown(f"**Indicadores ({periodo.lower()})**")
        st.dataframe(ind.reindex(columns=escolha), width="stretch")
        st.caption("Lucro / PL e Lucro / Ativo usam os saldos da data-base, e não a média do período.")

# --------------------------------------------------------------------- evolução
st.subheader("Lucro líquido por trimestre")
luc = dem[(dem["bloco"] == "Resultado")].dropna(subset=["valor_trimestre"])
fig, _ = grafico_lucro_trimestral(
    {r: luc.loc[luc["rotulo"] == r, ["anomes", "valor_trimestre"]]
        .rename(columns={"valor_trimestre": "valor"}) for r in escolha})
st.plotly_chart(estilo_grafico(fig, 380), width="stretch")
st.caption("Lucro do Resumo do IF.data, convertido de acumulado no semestre para trimestre. "
           "Cada empresa na sua cor; o último trimestre fica com a cor cheia.")

saida = pd.concat([bal.assign(bloco="Balanço"), dre.assign(bloco=f"DRE ({periodo})")])
st.download_button("Baixar a comparação (CSV)", csv_excel(saida.reset_index()),
                   file_name=f"comparativo_{anomes}.csv", mime="text/csv")

rodape()
