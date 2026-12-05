"""
Fase 3 · Carga no DuckDB e cálculo dos indicadores

Executa, em ordem, os arquivos da pasta sql/ e cria data/warehouse.duckdb com:
  stg_cadastro, stg_valores, stg_cosif (staging)
  dim_conglomerado_ip                  (universo: conglomerados liderados por IP)
  dim_conglomerado                     (todo o sistema, com o grupo do líder)
  fct_conglomerado_trimestre           (fatos por trimestre de todo o sistema)
  fct_cobertura_ip                     (cobertura do saldo pré-pago, balancete COSIF da IP)
  mart_indicadores, mart_segmento      (painel das IPs)
  mart_sistema, mart_grupo             (visão de todo o sistema, por segmento)
  mart_entidades, mart_demonstrativos  (balanço e DRE resumidos, individual e conglomerado)
  mart_ip_individual                   (IPs na visão individual)

Depois roda checagens de qualidade, mostra um resumo e exporta para data/app/
os Parquet que o app lê. A exportação só acontece se:
  - a data-base mais recente estiver completa (senão o script para com erro), e
  - o conteúdo mudou (senão os arquivos ficam como estão e não há commit novo).

Uso (na raiz do projeto, com o venv ativo):
  python src/load_duckdb.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb
import pandas as pd

from config import APP_DATA, MIN_COBERTURA_ULTIMA_DATA, RAW, REF_CONGLOMERADOS, ROOT, WAREHOUSE
from fonte_cosif import sql_fonte as sql_fonte_cosif
from qualidade import (DadosIncompletos, mesmos_dados, validar_contra_publicado,
                       validar_ultima_data)

BRASILIA = timezone(timedelta(hours=-3))
TABELAS_APP = {  # tabela -> chave única (para ordenar e comparar)
    "mart_indicadores": ["anomes", "cod_conglomerado"],
    "mart_segmento": ["anomes"],
    "mart_sistema": ["anomes", "cod_conglomerado"],   # todo o sistema (visão por segmento)
    "mart_grupo": ["anomes", "grupo"],
    # comparar empresas (individual ou conglomerado) e IPs individuais (sql/05_demonstrativos.sql)
    "mart_entidades": ["anomes", "visao", "cod"],
    "mart_demonstrativos": ["anomes", "visao", "cod", "bloco", "ordem", "item"],
    "mart_ip_individual": ["anomes", "cnpj"],
}

SQL_DIR = ROOT / "sql"


def executar_sql(con: duckdb.DuckDBPyConnection) -> None:
    arquivos = sorted(SQL_DIR.glob("*.sql"))
    if not arquivos:
        sys.exit(f"Nenhum .sql encontrado em {SQL_DIR}")
    for arq in arquivos:
        print(f"-> {arq.name}")
        sql = (arq.read_text(encoding="utf-8")
               .replace("{raw}", RAW.as_posix())
               .replace("{ref}", REF_CONGLOMERADOS.as_posix())
               .replace("{cosif}", sql_fonte_cosif(RAW)))
        con.execute(sql).fetchall()


CHECAGENS = {
    "Chave única (anomes, conglomerado) na tabela de fatos":
        "SELECT count(*) FROM (SELECT anomes, cod_conglomerado FROM fct_conglomerado_trimestre "
        "GROUP BY ALL HAVING count(*) > 1)",
    "Conglomerados de IP no cadastro ainda sem balanço (ficam fora do mart)":
        "SELECT count(*) FROM fct_conglomerado_trimestre WHERE ativo_total IS NULL AND universo_ip",
    "Basileia negativo (patrimônio negativo)":
        "SELECT count(*) FROM mart_indicadores WHERE indice_basileia < 0",
    "Basileia acima de 100% (RWA muito pequeno, marcado como não comparável)":
        "SELECT count(*) FROM mart_indicadores WHERE basileia_nao_comparavel",
    # ex.: SumUp e Credsystem, em que o saldo pré-pago está na SCFI/SCD do conglomerado
    "IPs com saldo pré-pago no IF.data, mas sem conta pré-paga no balancete da IP líder":
        "SELECT count(*) FROM mart_indicadores WHERE conta_pagamento_prepaga > 0 AND prepago_ip IS NULL "
        "AND anomes IN (SELECT DISTINCT anomes FROM stg_cosif)",
    "Empresas com balanço e DRE resumidos na última data-base (conglomerado / individual)":
        "SELECT string_agg(n::VARCHAR, ' / ' ORDER BY visao) FROM (SELECT visao, count(*) n "
        "FROM mart_entidades WHERE anomes = (SELECT max(anomes) FROM mart_entidades) GROUP BY 1)",
    "IPs na visão individual na última data-base (dentro de grupos de outros segmentos)":
        "SELECT count(*) || ' (' || count(*) FILTER (WHERE NOT lidera_conglomerado) || ')' "
        "FROM mart_ip_individual WHERE anomes = (SELECT max(anomes) FROM mart_ip_individual)",
    "Trimestres no universo":
        "SELECT count(DISTINCT anomes) FROM dim_conglomerado_ip",
}


def checar(con: duckdb.DuckDBPyConnection) -> None:
    print("\nChecagens de qualidade")
    for nome, sql in CHECAGENS.items():
        print(f"  {nome}: {con.execute(sql).fetchall()[0][0]}")


def resumo(con: duckdb.DuckDBPyConnection) -> None:
    print("\nSegmento por data-base")
    con.sql("""
        SELECT anomes,
               n_conglomerados                              AS conglom,
               round(ativo_total_segmento / 1e9, 1)         AS ativo_bi,
               round(mediana_basileia * 100, 1)             AS basileia_med_pct,
               round(mediana_roe_12m * 100, 1)              AS roe12m_med_pct,
               n_com_prejuizo_12m                           AS com_prejuizo,
               n_com_prepago_ip                             AS ip_prepago,
               n_cobertura_min_ok                           AS cob_min_ok,
               n_alerta_cobertura                           AS cob_max_baixa
        FROM mart_segmento ORDER BY anomes
    """).show(max_width=200)
    print("Todo o sistema na última data-base, por grupo")
    con.sql("""
        SELECT grupo, n_conglomerados AS conglom, round(ativo_total_grupo / 1e9, 1) AS ativo_bi,
               round(mediana_basileia * 100, 1) AS basileia_med_pct,
               round(mediana_roe_12m * 100, 1) AS roe12m_med_pct, n_com_prejuizo_12m AS com_prejuizo
        FROM mart_grupo WHERE anomes = (SELECT max(anomes) FROM mart_grupo)
        ORDER BY grupo = 'Todo o sistema', ativo_total_grupo DESC
    """).show(max_width=200)


def exportar_para_app(con: duckdb.DuckDBPyConnection) -> bool:
    """Exporta só as tabelas que o app usa, em Parquet (arquivos pequenos que vão
    para o GitHub e permitem publicar o app sem o banco inteiro).
    Devolve True se algum dado mudou."""
    APP_DATA.mkdir(parents=True, exist_ok=True)
    mudou = False
    for tabela, chaves in TABELAS_APP.items():
        arq = APP_DATA / f"{tabela}.parquet"
        novo = con.execute(f"SELECT * FROM {tabela} ORDER BY {', '.join(chaves)}").df()
        if arq.exists() and mesmos_dados(pd.read_parquet(arq), novo, chaves):
            print(f"  sem mudança: data/app/{tabela}.parquet")
            continue
        con.execute(f"COPY (SELECT * FROM {tabela} ORDER BY {', '.join(chaves)}) "
                    f"TO '{arq.as_posix()}' (FORMAT parquet, COMPRESSION zstd)").fetchall()
        print(f"  exportado:   data/app/{tabela}.parquet")
        mudou = True
    return mudou


def gravar_metadados(con: duckdb.DuckDBPyConnection) -> None:
    """data/app/metadata.json: o que o app mostra no rodapé ("dados até ...")."""
    datas = [r[0] for r in con.execute("SELECT anomes FROM mart_segmento ORDER BY 1").fetchall()]
    meta = {
        "primeira_data_base": datas[0],
        "ultima_data_base": datas[-1],
        "n_datas_base": len(datas),
        "atualizado_em": datetime.now(BRASILIA).strftime("%Y-%m-%d"),
    }
    (APP_DATA / "metadata.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"  metadados:   última data-base {datas[-1]}, {len(datas)} datas-base")


def main() -> None:
    WAREHOUSE.parent.mkdir(parents=True, exist_ok=True)
    print(f"Banco: {WAREHOUSE}")
    with duckdb.connect(str(WAREHOUSE)) as con:
        executar_sql(con)
        checar(con)
        resumo(con)
        seg_novo = con.execute("SELECT * FROM mart_segmento").df()
        arq_pub = APP_DATA / "mart_segmento.parquet"
        seg_pub = pd.read_parquet(arq_pub) if arq_pub.exists() else pd.DataFrame()
        try:
            validar_ultima_data(seg_novo, MIN_COBERTURA_ULTIMA_DATA)
            validar_contra_publicado(seg_novo, seg_pub)
        except DadosIncompletos as erro:
            sys.exit(f"\nERRO: {erro}\nO app não foi atualizado. Rode de novo em alguns dias.")
        print("\nExportando para o app")
        if exportar_para_app(con) or not (APP_DATA / "metadata.json").exists():
            gravar_metadados(con)
        else:
            print("  nenhum dado novo: o app continua como está")
    print("\nPronto.")


if __name__ == "__main__":
    main()
