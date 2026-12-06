"""Filtro de instituições com prejuízo e Índice de Basileia em queda.

Sem dependência do Streamlit, para poder ser testado (tests/test_alertas.py) e reaproveitado
no relatório ou na página do site.
"""
from __future__ import annotations

import pandas as pd

# critério de prejuízo -> (rótulo, descrição)
PREJUIZO = {
    "12m": ("Prejuízo nos últimos 12 meses", "soma do lucro líquido dos 4 últimos trimestres abaixo de zero"),
    "tri": ("Prejuízo no trimestre", "lucro líquido do trimestre da data-base abaixo de zero"),
}
# critério de queda do Basileia -> (rótulo, descrição)
QUEDA = {
    "12m": ("Queda em 12 meses", "Basileia menor que na mesma data-base do ano anterior"),
    "tri": ("Queda no trimestre", "Basileia menor que no trimestre anterior"),
    "3q": ("3 quedas seguidas", "Basileia caiu nos 3 últimos trimestres, um após o outro"),
}


def trimestre_anterior(anomes: pd.Series) -> pd.Series:
    """202603 -> 202512; 202606 -> 202603."""
    return (anomes - 3).where(anomes % 100 != 3, anomes - 100 + 9)


def com_basileia_anterior(df: pd.DataFrame) -> pd.DataFrame:
    """Acrescenta o Basileia do trimestre anterior (basileia_t1) e de 12 meses antes
    (basileia_a1), buscados pela data-base exata: se faltar um trimestre no histórico,
    a comparação fica nula em vez de pular para um trimestre mais antigo."""
    hist = df[["cod_conglomerado", "anomes", "indice_basileia"]]
    out = df.copy()
    for col, ref in (("basileia_t1", trimestre_anterior(out["anomes"])),
                     ("basileia_a1", out["anomes"] - 100)):
        out = out.drop(columns=col, errors="ignore").assign(_ref=ref.to_numpy()).merge(
            hist.rename(columns={"anomes": "_ref", "indice_basileia": col}),
            on=["cod_conglomerado", "_ref"], how="left").drop(columns="_ref")
    out["var_basileia_tri"] = out["indice_basileia"] - out["basileia_t1"]
    out["var_basileia_12m"] = out["indice_basileia"] - out["basileia_a1"]
    return out


def trimestres_seguidos_prejuizo(df: pd.DataFrame) -> pd.Series:
    """Quantos trimestres seguidos, até a data-base da linha, a instituição teve prejuízo
    no trimestre. Lacuna no histórico zera a contagem (não dá para afirmar a sequência)."""
    d = df[["cod_conglomerado", "anomes", "lucro_liquido_trim"]].sort_values(["cod_conglomerado", "anomes"])
    contagem, anterior, ultimo_cod, ultimo_anomes = [], 0, None, None
    for cod, anomes, lucro in d.itertuples(index=False):
        seguido = cod == ultimo_cod and ultimo_anomes == trimestre_anterior(pd.Series([anomes])).iloc[0]
        atual = (anterior + 1 if seguido else 1) if lucro < 0 else 0
        contagem.append(atual)
        anterior, ultimo_cod, ultimo_anomes = atual, cod, anomes
    return pd.Series(contagem, index=d.index).reindex(df.index)


def marcar(df: pd.DataFrame, prejuizo: str = "12m", queda: str = "12m",
           queda_min_pp: float = 0.0) -> pd.DataFrame:
    """Marca em cada linha (instituição x data-base) os dois critérios e o cruzamento.
    queda_min_pp: queda mínima em pontos percentuais para contar (ex.: 1.0 = 1 p.p.),
    para não pegar oscilações pequenas. Não se aplica ao critério de 3 quedas seguidas."""
    d = com_basileia_anterior(df)
    d["tri_seguidos_prejuizo"] = trimestres_seguidos_prejuizo(d)
    if prejuizo == "12m":
        d["tem_prejuizo"] = d["lucro_12m"] < 0
    elif prejuizo == "tri":
        d["tem_prejuizo"] = d["lucro_liquido_trim"] < 0
    else:
        raise ValueError(f"critério de prejuízo desconhecido: {prejuizo}")
    limite = queda_min_pp / 100
    if queda == "12m":
        d["basileia_em_queda"] = d["var_basileia_12m"] < -limite
    elif queda == "tri":
        d["basileia_em_queda"] = d["var_basileia_tri"] < -limite
    elif queda == "3q":
        d["basileia_em_queda"] = d["alerta_basileia_3_quedas"].astype("boolean")
    else:
        raise ValueError(f"critério de queda desconhecido: {queda}")
    # comparação com nulo (sem histórico) vira False: não dá para afirmar o alerta
    for c in ("tem_prejuizo", "basileia_em_queda"):
        d[c] = d[c].astype("boolean").fillna(False).astype(bool)
    d["prejuizo_e_queda"] = d["tem_prejuizo"] & d["basileia_em_queda"]
    return d


def evolucao(d: pd.DataFrame) -> pd.DataFrame:
    """Quantas instituições se enquadram em cada data-base (saída de marcar())."""
    return (d.groupby("anomes")
             .agg(n_instituicoes=("cod_conglomerado", "size"),
                  n_prejuizo=("tem_prejuizo", "sum"),
                  n_queda=("basileia_em_queda", "sum"),
                  n_ambos=("prejuizo_e_queda", "sum"))
             .reset_index())
