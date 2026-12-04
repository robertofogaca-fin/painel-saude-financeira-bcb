"""Testes da leitura dos balancetes COSIF (sem acessar a rede)."""
import io
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from config import CONTAS_COSIF  # noqa: E402
from fonte_cosif import datas_da_lista, ler_csv, ler_zip, sql_fonte  # noqa: E402

CSV = """Balancete/Balanco Geral (Documentos: 4010 - 4016)
Data de geracao dos dados: 2026-11-30
Fonte: Instituicoes financeiras
#DATA_BASE;DOCUMENTO;CNPJ;AGENCIA;NOME_INSTITUICAO;COD_CONGL;NOME_CONGL;TAXONOMIA;CONTA;NOME_CONTA;SALDO
202606;4010;13370835;;DOCK IP S.A.;;;IP;4193000009;CONTA DE PAGAMENTO PRÉ-PAGA;1997770876,88
202606;4010;13370835;;DOCK IP S.A.;;;IP;1420200001;BANCO CENTRAL - DEPÓSITOS DE MOEDA ELETRÔNICA;2074000000,00
202606;4010;13370835;;DOCK IP S.A.;;;IP;1311000004;TÍTULOS DE RENDA FIXA;120366989,64
202606;4016;13370835;;DOCK IP S.A.;;;IP;4193000009;CONTA DE PAGAMENTO PRÉ-PAGA;1997770876,88
202606;4010;123;;IP X;;;IP;1899600005;(-) PROVISÃO;-559735,32
"""


def test_le_so_contas_da_cobertura_do_documento_4010():
    df = ler_csv(CSV, CONTAS_COSIF)
    assert df.values.tolist() == [[202606, "13370835", "4193000009", 1997770876.88],
                                  [202606, "13370835", "1420200001", 2074000000.0]]


def test_le_zip_em_latin1_e_cnpj_com_zeros():
    texto = CSV.replace("13370835", "00360305")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("202606SOCIEDADES.CSV", texto.encode("latin-1"))
    df = ler_zip(buf.getvalue(), CONTAS_COSIF)
    assert set(df["cnpj"]) == {"00360305"}


def test_saldo_negativo():
    linha = CSV.splitlines()[:4] + ["202606;4010;1;;X;;;IP;1420600003;CONTA PI;-1234,50"]
    assert ler_csv("\n".join(linha), CONTAS_COSIF)["saldo"].tolist() == [pytest.approx(-1234.5)]


def test_datas_da_lista_so_trimestres_desde_o_inicio():
    lista = {"conteudo": [{"Nome": f"{am}SOCIEDADES.csv.zip", "Url": f"/x/{am}.zip"}
                          for am in (202607, 202606, 202605, 202603, 202306)]
             + [{"Nome": "LEIAME.pdf", "Url": "/x"}]}
    assert datas_da_lista(lista, 202309) == {202606: "/x/202606.zip", 202603: "/x/202603.zip"}


def test_sql_fonte_vazia_sem_arquivos(tmp_path):
    assert "WHERE false" in sql_fonte(tmp_path)
    (tmp_path / "cosif").mkdir()
    (tmp_path / "cosif" / "cosif_202606.parquet").write_bytes(b"")
    assert "read_parquet" in sql_fonte(tmp_path)
