"""Testes da conversão dos arquivos JSON do site do IF.data (sem acessar a rede)."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from fonte_site import (achar_relatorio, codigo_conglomerado, codigo_entidade,  # noqa: E402
                        contas_do_relatorio, converter_individual,
                        converter_cadastro, converter_valores, indexar_dados)


def _prud(cod, nome, td, seg_lider, sr="S5"):
    reg = {f"c{i}": "" for i in range(38)}
    e = 1_000_000_000 + int(cod[1:]) if cod.startswith("C") else int(cod)
    reg.update(c0=str(e), c33=cod.replace("C", "0"), c2=nome, c3="n4", c4=td, c6="2", c10="SP", c11="SAO PAULO", c12=sr,
               c14="", c29=seg_lider)
    return reg


def _indiv(cnpj, nome, segmento, congl, ativo):
    reg = {f"c{i}": "" for i in range(38)}
    reg.update(c0=cnpj.lstrip("0"), c33=cnpj, c2=nome, c8=segmento, c10="SP", c11="SAO PAULO", c12="S5", c15=congl,
               c37=str(ativo))
    return reg


PRUD = [
    _prud("C0000001", "A IP - PRUDENCIAL", "C", "41"),      # conglomerado liderado por IP, 1 IP
    _prud("C0000002", "B IP - PRUDENCIAL", "C", "41"),      # 2 IPs: líder conhecido no data/ref
    _prud("C0000003", "BANCO X - PRUDENCIAL", "C", "8"),    # liderado por banco
]
INDIV = [
    _indiv("11111111", "A IP S.A.", "41", "C0000001", 100),
    _indiv("22222222", "B MAIOR IP", "41", "C0000002", 900),
    _indiv("33333333", "B LIDER IP", "41", "C0000002", 50),
    _indiv("44444444", "X PAGAMENTOS IP", "41", "00000003", 10),   # IP dentro de banco: fica fora
                                                                   # (código sem o "C", como no site)
    _indiv("55555555", "BANCO X", "8", "C0000003", 5000),
]


def test_codigo_da_entidade():
    assert codigo_entidade(1000080099) == "C0080099"
    assert codigo_entidade(68987) == "00068987"
    assert codigo_conglomerado("00083670") == "C0083670"
    assert codigo_conglomerado("C0083670") == "C0083670"
    assert codigo_conglomerado("") is None


def test_cadastro_tem_a_linha_da_ip_lider():
    df = converter_cadastro(PRUD, INDIV, 202606, "41", {"C0000002": "33333333"})
    ips = df[df.SegmentoTb == "Instituição de Pagamento"].set_index("CodConglomeradoPrudencial")
    assert set(ips.index) == {"C0000001", "C0000002"}               # banco fica de fora
    assert ips.loc["C0000001", "CodInst"] == "11111111"             # única IP do conglomerado
    assert ips.loc["C0000002", "CodInst"] == "33333333"             # líder conhecido vence o maior
    assert (ips.CodInst == ips.CnpjInstituicaoLider).all()          # é o que o SQL procura
    congl = df[df.CodInst == "C0000002"].iloc[0]
    assert congl.Td == "C" and congl.NomeInstituicao == "B IP - PRUDENCIAL"


def test_sem_lider_conhecido_escolhe_a_maior_ip():
    df = converter_cadastro(PRUD, INDIV, 202606, "41", {})
    ip = df[(df.SegmentoTb == "Instituição de Pagamento") & (df.CodConglomeradoPrudencial == "C0000002")]
    assert ip.CodInst.tolist() == ["22222222"]


def test_formato_do_cadastro_mudou_avisa():
    with pytest.raises(ValueError):
        converter_cadastro([{"c0": "1"}], INDIV, 202606, "41")


def test_cadastro_individual_antigo_sem_c33_e_c37():
    # até 09/2024 o cadastro individual vem com c0..c31: CNPJ só no c0 (sem zeros) e sem ativo
    antigo = [{k: v for k, v in r.items() if int(k[1:]) <= 31} for r in INDIV]
    antigo[0]["c0"] = "1111111"                                     # CNPJ 01111111 sem o zero
    df = converter_cadastro(PRUD, antigo, 202409, "41", {"C0000002": "33333333"})
    ips = df[df.SegmentoTb == "Instituição de Pagamento"].set_index("CodConglomeradoPrudencial")
    assert ips.loc["C0000001", "CodInst"] == "01111111"
    assert ips.loc["C0000002", "CodInst"] == "33333333"


def test_cadastro_individual_inteiro():
    df = converter_individual(INDIV, 202606)
    assert len(df) == len(INDIV)
    assert {"anomes", "cnpj", "nome", "tipo_instituicao", "cod_conglomerado_prudencial"} <= set(df.columns)
    assert df["cnpj"].str.len().eq(8).all()
    assert df["cod_conglomerado_prudencial"].dropna().str.startswith("C").all()


def test_valores_no_formato_da_api():
    info = {10: {"id": 10, "lid": 140220, "n": "Ativo Total \n(k) = ...", "d": "[1000000009]"},
            11: {"id": 11, "lid": 3, "n": "UF"},                    # coluna de cadastro: ignorada
            12: {"id": 12, "lid": 140226, "n": "Conta de Pagamento Pré-Paga", "d": "[4193000009]"}}
    trels = [{"trel": {"n": "Resumo", "s": [{"id": 1009}],
                       "c": [{"ifd": 11}, {"ifd": 10, "sc": [{"ifd": 12}]}]}}]
    contas = contas_do_relatorio(achar_relatorio(trels, "Resumo", 1009), info)
    assert set(contas) == {"140220", "140226"}
    valores = indexar_dados([{"values": [{"e": 1000000001, "v": [{"i": 140220, "v": 1.5e9},
                                                                  {"i": 99999, "v": 7}]}]}])
    df = converter_valores(valores, contas, 202606)
    assert df.to_dict("records") == [{"AnoMes": 202606, "CodInst": "C0000001", "Conta": "140220",
                                      "NomeColuna": "Ativo Total \n(k) = ...",
                                      "DescricaoColuna": "[1000000009]", "Saldo": 1.5e9}]
    with pytest.raises(ValueError):
        achar_relatorio(trels, "Passivo", 1009)


def test_historico_cobre_o_inicio_da_serie():
    hist = Path(__file__).resolve().parents[1] / "data" / "historico"
    datas = sorted(int(p.stem.split("_")[1]) for p in (hist / "cadastro").glob("*.parquet"))
    assert datas[:1] == [202309] and datas[-1] == 202412
    for rel in ("resumo", "dre", "capital"):
        assert len(list((hist / "valores" / rel).glob("*.parquet"))) == len(datas)
    cad = pd.read_parquet(hist / "cadastro" / "cadastro_202412.parquet")
    assert (cad.SegmentoTb == "Instituição de Pagamento").sum() > 100
