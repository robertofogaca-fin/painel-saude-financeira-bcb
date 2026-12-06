"""Filtro prejuízo x Basileia em queda (app/alertas.py)."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from alertas import evolucao, marcar, trimestre_anterior, trimestres_seguidos_prejuizo  # noqa: E402


def _base():
    # A: prejuízo e Basileia caindo; B: prejuízo e Basileia subindo; C: lucro e Basileia caindo;
    # D: sem o trimestre de 12/2025 (lacuna) -> queda no trimestre não pode ser afirmada
    linhas = []
    datas = [202506, 202509, 202512, 202603, 202606]
    for cod, bas, lucro in (("A", [.20, .19, .18, .17, .15], -10), ("B", [.15, .16, .17, .18, .19], -5),
                            ("C", [.20, .19, .18, .17, .16], 8), ("D", [.30, .29, None, .27, .26], -1)):
        for a, b in zip(datas, bas):
            if cod == "D" and a == 202512:
                continue
            linhas.append(dict(cod_conglomerado=cod, anomes=a, indice_basileia=b,
                               lucro_12m=lucro * 4, lucro_liquido_trim=lucro,
                               alerta_basileia_3_quedas=cod in ("A", "C") and a >= 202603))
    return pd.DataFrame(linhas)


def test_trimestre_anterior():
    s = pd.Series([202603, 202606, 202609, 202612])
    assert trimestre_anterior(s).tolist() == [202512, 202603, 202606, 202609]


def test_cruzamento_12m():
    d = marcar(_base(), "12m", "12m")
    u = d[d.anomes == 202606].set_index("cod_conglomerado")
    assert u.loc["A", "prejuizo_e_queda"]
    assert not u.loc["B", "prejuizo_e_queda"]      # Basileia subiu
    assert not u.loc["C", "prejuizo_e_queda"]      # teve lucro
    assert round(u.loc["A", "var_basileia_12m"], 4) == -0.05


def test_queda_minima_em_pp():
    d = marcar(_base(), "12m", "tri", queda_min_pp=1.5)
    u = d[d.anomes == 202606].set_index("cod_conglomerado")
    assert u.loc["A", "basileia_em_queda"]         # caiu 2 p.p.
    assert not u.loc["D", "basileia_em_queda"]     # caiu 1 p.p.


def test_lacuna_no_historico_nao_compara_com_trimestre_mais_antigo():
    d = marcar(_base(), "tri", "tri")
    u = d[d.anomes == 202603].set_index("cod_conglomerado")
    assert pd.isna(u.loc["D", "basileia_t1"])
    assert not u.loc["D", "prejuizo_e_queda"]


def test_tres_quedas_e_evolucao():
    d = marcar(_base(), "12m", "3q")
    ev = evolucao(d).set_index("anomes")
    assert ev.loc[202606, "n_ambos"] == 1          # só A
    assert ev.loc[202606, "n_instituicoes"] == 4


def test_trimestres_seguidos_de_prejuizo():
    df = pd.DataFrame(dict(cod_conglomerado=["X"] * 5 + ["Y"] * 3,
                           anomes=[202506, 202509, 202512, 202603, 202606, 202512, 202606, 202609],
                           lucro_liquido_trim=[-1, 2, -1, -1, -1, -1, -1, -1]))
    # X: lucro em 09/25 zera; Y: falta 03/26, a sequência recomeça
    assert trimestres_seguidos_prejuizo(df).tolist() == [1, 0, 1, 2, 3, 1, 1, 2]
