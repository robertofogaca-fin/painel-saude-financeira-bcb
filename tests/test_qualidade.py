"""Testes das regras que decidem se dados novos podem ir para o app."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from qualidade import (DadosIncompletos, mesmos_dados, validar_contra_publicado,  # noqa: E402
                       validar_ultima_data)


def _seg(n_ultima, basileia_ultima=0.30):
    return pd.DataFrame({
        "anomes": [202603, 202606],
        "n_conglomerados": [150, n_ultima],
        "mediana_basileia": [0.28, basileia_ultima],
    })


def test_ultima_data_completa_passa():
    validar_ultima_data(_seg(153), 0.90)


def test_ultima_data_encolhida_para_a_carga():
    with pytest.raises(DadosIncompletos):
        validar_ultima_data(_seg(40), 0.90)          # cadastro publicado, balanços ainda não


def test_ultima_data_sem_basileia_para_a_carga():
    with pytest.raises(DadosIncompletos):
        validar_ultima_data(_seg(153, basileia_ultima=None), 0.90)


def test_mesmos_dados_ignora_ordem_e_ruido_de_arredondamento():
    a = pd.DataFrame({"anomes": [1, 2], "valor": [0.1 + 0.2, 1e9], "flag": [True, None]})
    b = pd.DataFrame({"anomes": [2, 1], "valor": [1e9 + 1e-7, 0.3], "flag": [pd.NA, True]})
    assert mesmos_dados(a, b, ["anomes"])


def test_mesmos_dados_detecta_mudanca():
    a = pd.DataFrame({"anomes": [1, 2], "valor": [1.0, 2.0]})
    assert not mesmos_dados(a, a.assign(valor=[1.0, 2.5]), ["anomes"])
    assert not mesmos_dados(a, pd.concat([a, a.tail(1).assign(anomes=3)]), ["anomes"])


def test_universo_vazio_para_a_carga():
    with pytest.raises(DadosIncompletos):
        validar_ultima_data(_seg(153).iloc[0:0], 0.90)


def test_nao_perde_historico_publicado():
    publicado = pd.DataFrame({"anomes": [202603, 202606], "n_conglomerados": [150, 153]})
    validar_contra_publicado(publicado.assign(n_conglomerados=[151, 153]), publicado)
    with pytest.raises(DadosIncompletos):
        validar_contra_publicado(publicado.tail(1), publicado)            # sumiu 202603
    with pytest.raises(DadosIncompletos):
        validar_contra_publicado(publicado.assign(n_conglomerados=[150, 20]), publicado)
