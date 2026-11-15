"""
Fase 3 · Carga no DuckDB e cálculo dos indicadores

Executa, em ordem, os arquivos da pasta sql/ e cria data/warehouse.duckdb com:
  stg_cadastro, stg_valores            (staging)
  dim_conglomerado_ip                  (universo: conglomerados liderados por IP)
  fct_conglomerado_trimestre           (fatos por trimestre, lucro já trimestralizado)
  mart_indicadores, mart_segmento      (o que o app vai usar)

Depois roda checagens de qualidade e mostra um resumo.

Uso (na raiz do projeto, com o venv ativo):
  python src/load_duckdb.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import duckdb

from config import APP_DATA, RAW, ROOT, WAREHOUSE

SQL_DIR = ROOT / "sql"


def executar_sql(con: duckdb.DuckDBPyConnection) -> None:
    arquivos = sorted(SQL_DIR.glob("*.sql"))
    if not arquivos:
        sys.exit(f"Nenhum .sql encontrado em {SQL_DIR}")
    for arq in arquivos:
        print(f"-> {arq.name}")
        sql = arq.read_text(encoding="utf-8").replace("{raw}", RAW.as_posix())
        con.execute(sql).fetchall()


CHECAGENS = {
    "Chave única (anomes, conglomerado) na tabela de fatos":
        "SELECT count(*) FROM (SELECT anomes, cod_conglomerado FROM fct_conglomerado_trimestre "
        "GROUP BY ALL HAVING count(*) > 1)",
    "Conglomerados no cadastro ainda sem balanço (ficam fora do mart)":
        "SELECT count(*) FROM fct_conglomerado_trimestre WHERE ativo_total IS NULL",
    "Basileia negativo (patrimônio negativo)":
        "SELECT count(*) FROM mart_indicadores WHERE indice_basileia < 0",
    "Basileia acima de 100% (RWA muito pequeno, marcado como não comparável)":
        "SELECT count(*) FROM mart_indicadores WHERE basileia_nao_comparavel",
    "Trimestres no universo":
        "SELECT count(DISTINCT anomes) FROM dim_conglomerado_ip",
}


def checar(con: duckdb.DuckDBPyConnection) -> None:
    print("\nChecagens de qualidade")
    for nome, sql in CHECAGENS.items():
        print(f"  {nome}: {con.execute(sql).fetchall()[0][0]}")


def resumo(con: duckdb.DuckDBPyConnection) -> None:
    print("\nSegmento por data-base")
    print(con.sql("""
        SELECT anomes,
               n_conglomerados                              AS conglom,
               round(ativo_total_segmento / 1e9, 1)         AS ativo_bi,
               round(mediana_basileia * 100, 1)             AS basileia_med_pct,
               round(mediana_roe_12m * 100, 1)              AS roe12m_med_pct,
               n_com_prejuizo_12m                           AS com_prejuizo
        FROM mart_segmento ORDER BY anomes
    """))


def exportar_para_app(con: duckdb.DuckDBPyConnection) -> None:
    """Exporta só as tabelas que o app usa, em Parquet (arquivos pequenos que vão
    para o GitHub e permitem publicar o app sem o banco inteiro)."""
    APP_DATA.mkdir(parents=True, exist_ok=True)
    for tabela in ("mart_indicadores", "mart_segmento"):
        destino = (APP_DATA / f"{tabela}.parquet").as_posix()
        con.execute(f"COPY {tabela} TO '{destino}' (FORMAT parquet)").fetchall()
        print(f"  exportado: data/app/{tabela}.parquet")


def main() -> None:
    WAREHOUSE.parent.mkdir(parents=True, exist_ok=True)
    print(f"Banco: {WAREHOUSE}")
    with duckdb.connect(str(WAREHOUSE)) as con:
        executar_sql(con)
        checar(con)
        resumo(con)
        print("\nExportando para o app")
        exportar_para_app(con)
    print("\nPronto.")


if __name__ == "__main__":
    main()
