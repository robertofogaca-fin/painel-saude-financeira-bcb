"""
Testes do pipeline SQL com dados fictícios (não acessam a API do BCB).

Cenário:
  - IP_A lidera o próprio conglomerado (CP_A)        -> entra no universo
  - IP_B está dentro de um conglomerado de banco (CP_X) -> fica de fora
  - Lucro acumulado no semestre: mar=10, jun=25, set=12, dez=30, mar=11
    -> trimestres: 10, 15, 12, 18, 11
  - Balancete COSIF da IP_A (cobertura do saldo pré-pago) só em 12/2024 e 03/2025
"""
import sys
from pathlib import Path

import duckdb
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from fonte_cosif import sql_fonte  # noqa: E402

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
    # tipo do líder: 41 = IP, 8 = banco múltiplo (as linhas das IPs repetem o do conglomerado)
    df["SegmentoLider"] = ["41", "8", "41", "8"]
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
    # IP_B: valores da visão individual (IP dentro do conglomerado do banco)
    for cod in ("CP_A", "CP_X") + (("IP_B",) if relatorio == "resumo" else ()):
        for nome, saldo in itens:
            linhas.append({**base, "CodInst": cod, "NomeColuna": nome, "Saldo": float(saldo)})
    # simula a duplicação que a API devolveu em 202509
    return pd.DataFrame(linhas * 2)


REF_CSV = ("cod_conglomerado,nome_conglomerado,segmento_prudencial,tcb,cnpj_lider,anomes_referencia\n"
           "CP_A,A IP REF - PRUDENCIAL,S5,N4,IP_A,202503\n")


# Balancete COSIF da IP_A: (conta, saldo). IP_B não é líder e não deve entrar.
COSIF = {
    # 12/2024: 50 na CCME e 10 em compromissadas para 100 de saldo -> 50% a 60%, com alerta.
    # Os 500 na Conta PI não contam para a exigência e não podem mudar a cobertura
    202412: [("4193000009", 100), ("1420200001", 50), ("1211000001", 10), ("1420600003", 500)],
    # 03/2025: 90 + 5 nas contas da norma e mais 2 em compromissadas -> 95% a 97%: abaixo de
    # 100%, mas dentro da folga de 5 pontos, sem alerta
    202503: [("4193000009", 100), ("1420200001", 90), ("1362500003", 5), ("1211000001", 2)],
}


def _cosif(raw):
    pasta = raw / "cosif"
    pasta.mkdir()
    for am, contas in COSIF.items():
        linhas = [(am, cnpj, c, float(v)) for cnpj in ("IP_A", "IP_B") for c, v in contas]
        pd.DataFrame(linhas, columns=["anomes", "cnpj", "conta", "saldo"]).to_parquet(
            pasta / f"cosif_{am}.parquet")


def _individual(raw, anomes):
    # cadastro individual: tipo 41 = IP, 8 = banco múltiplo
    pasta = raw / "individual"
    pasta.mkdir(exist_ok=True)
    pd.DataFrame({
        "anomes": anomes, "cnpj": ["IP_A", "IP_B", "BANCO_X"],
        "nome": ["IP A S.A.", "IP B S.A.", "BANCO X S.A."], "tcb": ["n4", "n4", "b1"],
        "tipo_instituicao": ["41", "41", "8"], "uf": "SP", "municipio": "São Paulo",
        "segmento_prudencial": ["S5", "S5", "S3"], "cod_conglomerado_prudencial": ["CP_A", "CP_X", "CP_X"],
        "nome_conglomerado_prudencial": ["A IP - PRUDENCIAL", "BANCO X - PRUDENCIAL", "BANCO X - PRUDENCIAL"],
    }).to_parquet(pasta / f"individual_{anomes}.parquet")


def _montar(tmp_path_factory, com_linhas_conglomerado=True, com_cosif=True):
    raw = tmp_path_factory.mktemp("raw")
    if com_cosif:
        _cosif(raw)
    ref = raw / "ref.csv"
    ref.write_text(REF_CSV, encoding="utf-8")
    for i, am in enumerate(TRIMESTRES):
        (raw / "cadastro").mkdir(exist_ok=True)
        cad = _cadastro(am)
        if not com_linhas_conglomerado:
            cad = cad[cad["Td"] == "I"]
        cad.to_parquet(raw / "cadastro" / f"cadastro_{am}.parquet")
        _individual(raw, am)
        for rel in ("resumo", "capital", "dre"):
            pasta = raw / "valores" / rel
            pasta.mkdir(parents=True, exist_ok=True)
            _valores(am, rel, i).to_parquet(pasta / f"valores_{am}.parquet")
    c = duckdb.connect()
    for arq in sorted(SQL_DIR.glob("*.sql")):
        sql = arq.read_text(encoding="utf-8").replace("{raw}", raw.as_posix())
        sql = sql.replace("{cosif}", sql_fonte(raw))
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
    t = _df(con, "SELECT anomes, lucro_liquido_trim FROM fct_conglomerado_trimestre "
                 "WHERE cod_conglomerado = 'CP_A' ORDER BY anomes")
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


def test_cobertura_faixa_e_alerta(con):
    r = _df(con, "SELECT anomes, prepago_ip, cobertura_min, cobertura_max, alerta_cobertura "
                 "FROM mart_indicadores ORDER BY anomes").set_index("anomes")
    assert r.loc[202503, "cobertura_min"] == pytest.approx(0.95)
    assert r.loc[202503, "cobertura_max"] == pytest.approx(0.97)
    assert not r.loc[202503, "alerta_cobertura"]
    assert r.loc[202412, "cobertura_min"] == pytest.approx(0.50)
    assert r.loc[202412, "cobertura_max"] == pytest.approx(0.60)
    assert r.loc[202412, "alerta_cobertura"]
    assert r.loc[202403, ["prepago_ip", "cobertura_min", "alerta_cobertura"]].isna().all()


def test_cobertura_no_segmento(con):
    s = _df(con, "SELECT anomes, n_com_prepago_ip, n_cobertura_min_ok, n_alerta_cobertura "
                 "FROM mart_segmento ORDER BY anomes").set_index("anomes")
    assert s.loc[202412].tolist() == [1, 0, 1]
    assert s.loc[202503].tolist() == [1, 0, 0]
    assert s.loc[202403].tolist() == [0, 0, 0]


def test_sem_balancetes_cosif_o_painel_funciona(tmp_path_factory):
    # antes da primeira extração dos balancetes, a cobertura fica nula e o resto não muda
    c = _montar(tmp_path_factory, com_cosif=False)
    r = _df(c, "SELECT * FROM mart_indicadores")
    assert len(r) == len(TRIMESTRES)
    assert r["cobertura_min"].isna().all() and r["alerta_cobertura"].isna().all()


def test_sistema_tem_todos_os_conglomerados_por_grupo(con):
    # a visão de todo o sistema inclui o banco; o painel das IPs continua só com a IP
    g = _df(con, "SELECT DISTINCT cod_conglomerado, grupo, universo_ip FROM mart_sistema "
                 "ORDER BY 1").values.tolist()
    assert g == [["CP_A", "Instituições de pagamento", True], ["CP_X", "Bancos", False]]
    assert set(_df(con, "SELECT DISTINCT cod_conglomerado FROM mart_indicadores")["cod_conglomerado"]) == {"CP_A"}


def test_comparativo_por_grupo(con):
    m = _df(con, "SELECT grupo, n_conglomerados, ativo_total_grupo FROM mart_grupo "
                 "WHERE anomes = 202503 ORDER BY grupo").values.tolist()
    assert m == [["Bancos", 1, 1400.0], ["Instituições de pagamento", 1, 1400.0],
                 ["Todo o sistema", 2, 2800.0]]


def test_demonstrativos_nas_duas_visoes(con):
    d = _df(con, "SELECT visao, cod, valor, valor_trimestre, valor_12m FROM mart_demonstrativos "
                 "WHERE anomes = 202503 AND item = 'Ativo total' ORDER BY visao, cod")
    assert d[["visao", "cod"]].values.tolist() == [["Conglomerado", "CP_A"], ["Conglomerado", "CP_X"],
                                                   ["Individual", "IP_B"]]
    assert (d["valor"] == 1400).all() and (d["valor_12m"] == 1400).all()   # saldo: igual nas três


def test_lucro_trimestral_e_12m_da_ip_individual(con):
    r = _df(con, "SELECT anomes, nome_conglomerado, lucro_liquido_trim, lucro_12m, roe_12m, "
                 "lidera_conglomerado FROM mart_ip_individual WHERE cnpj = 'IP_B' ORDER BY anomes")
    assert r["lucro_liquido_trim"].tolist() == [10, 15, 12, 18, 11]
    assert r["lucro_12m"].iloc[-1] == 56
    assert r["roe_12m"].iloc[-1] == pytest.approx(56 / 200)
    assert not r["lidera_conglomerado"].any()          # IP_B está no conglomerado do banco
    assert r["nome_conglomerado"].iloc[-1] == "BANCO X - PRUDENCIAL"
