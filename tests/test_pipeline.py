"""
Testes do pipeline SQL com dados fictícios (não acessam a API do BCB).

Cenário:
  - IP_A lidera o próprio conglomerado (CP_A)        -> entra no universo
  - IP_B está dentro de um conglomerado de banco (CP_X) -> fica de fora
  - Lucro acumulado no semestre: mar=10, jun=25, set=12, dez=30, mar=11
    -> trimestres: 10, 15, 12, 18, 11
"""
from pathlib import Path

import duckdb
import pandas as pd
import pytest

SQL_DIR = Path(__file__).resolve().parents[1] / "sql"
TRIMESTRES = [202403, 202406, 202409, 202412, 202503]
LUCRO_ACUM = [10, 25, 12, 30, 11]


def _cadastro(anomes):
    linhas = [
        # IPs
        ("IP_A", "IP A S.A.", "N4", "I", "Instituição de Pagamento", "S5", "A", "CP_A", "IP_A"),
        ("IP_B", "IP B S.A.", "N4", "I", "Instituição de Pagamento", "S5", "A", "CP_X", "BANCO_X"),
        # conglomerados prudenciais
        ("CP_A", "A IP - PRUDENCIAL", "N4", "C", None, "S5", "A", "CP_A", "IP_A"),
        ("CP_X", "BANCO X - PRUDENCIAL", "B1", "C", None, "S3", "A", "CP_X", "BANCO_X"),
    ]
    df = pd.DataFrame(linhas, columns=["CodInst", "NomeInstituicao", "Tcb", "Td", "SegmentoTb",
                                       "Sr", "Situacao", "CodConglomeradoPrudencial",
                                       "CnpjInstituicaoLider"])
    df["Uf"], df["Municipio"], df["CodConglomeradoFinanceiro"] = "SP", "São Paulo", None
    return df


def _valores(anomes, relatorio, i):
    base = {"AnoMes": str(anomes), "Conta": "0"}
    if relatorio == "resumo":
        itens = [("Ativo Total", 1000 + 100 * i), ("Patrimônio Líquido", 200),
                 ("Lucro Líquido", LUCRO_ACUM[i]), ("Captações", 500),
                 ("Carteira de Crédito Classificada", 300)]
    elif relatorio == "capital":
        itens = [("Índice de Basileia \n(n) = (e) / (j)", 0.20 - 0.01 * i)]
    else:
        itens = [("Despesas de Pessoal \n(o)", -5), ("Despesas Administrativas \n(p)", -5)]
    linhas = []
    for cod in ("CP_A", "CP_X"):
        for nome, saldo in itens:
            linhas.append({**base, "CodInst": cod, "NomeColuna": nome, "Saldo": float(saldo)})
    # simula a duplicação que a API devolveu em 202509
    return pd.DataFrame(linhas * 2)


REF_CSV = ("cod_conglomerado,nome_conglomerado,segmento_prudencial,tcb,cnpj_lider,anomes_referencia\n"
           "CP_A,A IP REF - PRUDENCIAL,S5,N4,IP_A,202503\n")


def _montar(tmp_path_factory, com_linhas_conglomerado=True):
    raw = tmp_path_factory.mktemp("raw")
    ref = raw / "ref.csv"
    ref.write_text(REF_CSV, encoding="utf-8")
    for i, am in enumerate(TRIMESTRES):
        (raw / "cadastro").mkdir(exist_ok=True)
        cad = _cadastro(am)
        if not com_linhas_conglomerado:
            cad = cad[cad["Td"] == "I"]
        cad.to_parquet(raw / "cadastro" / f"cadastro_{am}.parquet")
        for rel in ("resumo", "capital", "dre"):
            pasta = raw / "valores" / rel
            pasta.mkdir(parents=True, exist_ok=True)
            _valores(am, rel, i).to_parquet(pasta / f"valores_{am}.parquet")
    c = duckdb.connect()
    for arq in sorted(SQL_DIR.glob("*.sql")):
        sql = arq.read_text(encoding="utf-8").replace("{raw}", raw.as_posix())
        c.execute(sql.replace("{ref}", ref.as_posix())).fetchall()
    return c


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    c = _montar(tmp_path_factory)
    yield c
    c.close()


def _df(con, sql):
    return con.execute(sql).df()


def test_universo_so_ip_lider(con):
    u = _df(con, "SELECT DISTINCT cod_conglomerado FROM dim_conglomerado_ip")
    assert u["cod_conglomerado"].tolist() == ["CP_A"]


def test_sem_duplicatas(con):
    n = _df(con, "SELECT count(*) n FROM stg_valores WHERE cod_inst='CP_A' AND anomes=202403 "
                 "AND relatorio='resumo' AND nome_coluna='Ativo Total'")["n"][0]
    assert n == 1


def test_nome_coluna_sem_formula(con):
    nomes = set(_df(con, "SELECT DISTINCT nome_coluna FROM stg_valores")["nome_coluna"])
    assert "Índice de Basileia" in nomes


def test_lucro_trimestralizado(con):
    t = _df(con, "SELECT anomes, lucro_liquido_trim FROM fct_conglomerado_trimestre ORDER BY anomes")
    assert t["lucro_liquido_trim"].tolist() == [10, 15, 12, 18, 11]


def test_carteira_nome_antigo_unificado(con):
    t = _df(con, "SELECT carteira_credito FROM fct_conglomerado_trimestre")
    assert (t["carteira_credito"] == 300).all()


def test_roe_12m(con):
    r = _df(con, "SELECT anomes, lucro_12m, roe_12m FROM mart_indicadores ORDER BY anomes")
    ultimo = r.iloc[-1]
    assert ultimo["lucro_12m"] == 15 + 12 + 18 + 11          # 4 últimos trimestres
    assert ultimo["roe_12m"] == pytest.approx(56 / 200)     # PL médio = 200
    assert r["roe_12m"].iloc[:4].isna().all()               # sem 12 meses, sem ROE


def test_alerta_basileia_em_queda(con):
    r = _df(con, "SELECT anomes, alerta_basileia_3_quedas a FROM mart_indicadores ORDER BY anomes")
    assert r["a"].iloc[-1]


def test_cadastro_sem_linhas_de_conglomerado_usa_referencia(tmp_path_factory):
    # a API passou a devolver só as instituições (Td = 'I'): o universo é o mesmo
    # e o nome do conglomerado vem de data/ref/
    c = _montar(tmp_path_factory, com_linhas_conglomerado=False)
    d = _df(c, "SELECT DISTINCT cod_conglomerado, nome_conglomerado, segmento_prudencial "
               "FROM dim_conglomerado_ip")
    assert d.values.tolist() == [["CP_A", "A IP REF - PRUDENCIAL", "S5"]]
    assert len(_df(c, "SELECT * FROM mart_indicadores")) == len(TRIMESTRES)
