"""Regras de qualidade usadas antes de publicar dados novos no app.

Ficam separadas da carga para poderem ser testadas sem DuckDB nem API.
"""
from __future__ import annotations

import pandas as pd
from pandas.testing import assert_frame_equal


class DadosIncompletos(Exception):
    """A data-base mais recente ainda não está completa no IF.data."""


def validar_ultima_data(seg: pd.DataFrame, min_cobertura: float) -> None:
    """Confere se a data-base mais recente parece completa.

    O BCB às vezes publica o cadastro antes de todos os balanços. Nesse caso a data
    nova aparece com muito menos conglomerados (ou sem Basileia) e não pode ir para o app.
    `seg` é o mart_segmento: uma linha por data-base.
    """
    seg = seg.sort_values("anomes")
    if seg.empty:
        raise DadosIncompletos("nenhum conglomerado no universo: o cadastro do IF.data mudou "
                               "ou não foi baixado.")
    if len(seg) < 2:
        return
    ultima, anterior = seg.iloc[-1], seg.iloc[-2]
    cobertura = ultima["n_conglomerados"] / anterior["n_conglomerados"]
    if cobertura < min_cobertura:
        raise DadosIncompletos(
            f"{int(ultima['anomes'])}: {int(ultima['n_conglomerados'])} conglomerados contra "
            f"{int(anterior['n_conglomerados'])} na data anterior ({cobertura:.0%}). "
            "A publicação do BCB parece incompleta."
        )
    if pd.isna(ultima["mediana_basileia"]):
        raise DadosIncompletos(f"{int(ultima['anomes'])}: relatório de capital sem Índice de Basileia.")


def validar_contra_publicado(seg_novo: pd.DataFrame, seg_publicado: pd.DataFrame) -> None:
    """O app nunca deve perder histórico nem encolher numa data-base que já mostrava.

    Protege contra mudanças na fonte (ex.: o BCB alterar o cadastro e o filtro do
    universo deixar de encontrar as IPs).
    """
    if seg_publicado.empty:
        return
    faltando = sorted(set(seg_publicado["anomes"]) - set(seg_novo["anomes"]))
    if faltando:
        raise DadosIncompletos(f"datas-base que o app já mostra sumiram do resultado: {faltando}")
    junto = seg_publicado.merge(seg_novo, on="anomes", suffixes=("_pub", "_novo"))
    queda = junto[junto["n_conglomerados_novo"] < 0.9 * junto["n_conglomerados_pub"]]
    if not queda.empty:
        datas = queda["anomes"].tolist()
        raise DadosIncompletos(f"o número de conglomerados caiu mais de 10% em datas-base já "
                               f"publicadas: {datas}. Verifique o cadastro do IF.data.")


def mesmos_dados(antigo: pd.DataFrame, novo: pd.DataFrame, chaves: list[str]) -> bool:
    """True se as duas tabelas têm o mesmo conteúdo.

    Compara por conteúdo, e não pelo arquivo: somas em ponto flutuante podem variar
    na última casa decimal entre execuções, e isso não deve gerar um commit novo.
    """
    if list(antigo.columns) != list(novo.columns) or len(antigo) != len(novo):
        return False
    # convert_dtypes: o mesmo dado pode vir como None (objeto) do Parquet e como
    # pd.NA (booleano) do DuckDB; com tipos anuláveis os dois lados ficam iguais
    a = antigo.sort_values(chaves).reset_index(drop=True).convert_dtypes()
    b = novo.sort_values(chaves).reset_index(drop=True).convert_dtypes()
    try:
        assert_frame_equal(a, b, check_dtype=False, rtol=1e-9, atol=1e-6)
    except AssertionError:
        return False
    return True
