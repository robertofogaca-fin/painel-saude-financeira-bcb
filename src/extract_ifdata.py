"""
Fase 2 · Extração do IF.data (Banco Central)

Baixa, para todas as datas-base publicadas desde DATA_INICIAL (config.py):
  - o cadastro de instituições (IfDataCadastro)
  - os relatórios do MVP na visão de conglomerado prudencial (IfDataValores)

Salva tudo em Parquet, sem filtrar nada (o filtro do universo é feito na Fase 3):
  data/raw/cadastro/cadastro_AAAAMM.parquet
  data/raw/valores/<relatorio>/valores_AAAAMM.parquet
  data/raw/manifesto_extracao.csv   (o que foi baixado e quantas linhas)

Uso (na raiz do projeto, com o venv ativo):
  python src/extract_ifdata.py                 # baixa só o que ainda não existe
  python src/extract_ifdata.py --recentes 2    # baixa de novo as 2 datas mais recentes
                                               # (o BCB às vezes revisa a última publicação)
  python src/extract_ifdata.py --force         # baixa de novo tudo
"""
from __future__ import annotations

import argparse
import time
from datetime import date, datetime

import pandas as pd
from bcb import IFDATA

from config import (DATA_INICIAL, ESPERA_BASE_S, RAW, RELATORIOS, TENTATIVAS, TIMEOUT_S,
                    TIPO_INSTITUICAO)

ifdata = IFDATA(timeout=TIMEOUT_S)
EP_CAD = ifdata.get_endpoint("IfDataCadastro")
EP_VAL = ifdata.get_endpoint("IfDataValores")


# ---------------------------------------------------------------- utilidades
def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def com_retentativa(func, *args, **kwargs) -> pd.DataFrame:
    """Repete a chamada em caso de falha de rede, com espera crescente."""
    for tentativa in range(1, TENTATIVAS + 1):
        try:
            return func(*args, **kwargs)
        except KeyError:
            # A API devolveu lista vazia e o python-bcb não achou a coluna 'Data'.
            return pd.DataFrame()
        except Exception as erro:  # noqa: BLE001
            if tentativa == TENTATIVAS:
                raise
            espera = ESPERA_BASE_S * tentativa
            log(f"  falha ({type(erro).__name__}); nova tentativa em {espera}s")
            time.sleep(espera)
    return pd.DataFrame()


def trimestres_candidatos(hoje: date | None = None, desde: int = DATA_INICIAL) -> list[int]:
    """AAAAMM de mar/jun/set/dez entre `desde` e hoje, do mais recente para o mais antigo."""
    hoje = hoje or date.today()
    out = []
    for ano in range(hoje.year, desde // 100 - 1, -1):
        for mes in (12, 9, 6, 3):
            anomes = ano * 100 + mes
            if desde <= anomes and (ano, mes) <= (hoje.year, hoje.month):
                out.append(anomes)
    return out


# ---------------------------------------------------------------- consultas
def baixar_cadastro(anomes: int) -> pd.DataFrame:
    return EP_CAD.query().parameters(AnoMes=anomes).collect()


def baixar_valores(anomes: int, relatorio: str) -> pd.DataFrame:
    return (
        EP_VAL.query()
        .parameters(AnoMes=anomes, TipoInstituicao=TIPO_INSTITUICAO, Relatorio=relatorio)
        .collect()
    )


# ---------------------------------------------------------------- pipeline
def salvar(df: pd.DataFrame, caminho) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(caminho, index=False)


def extrair(force: bool, recentes: int = 0) -> pd.DataFrame:
    manifesto = []
    publicados = 0

    for anomes in trimestres_candidatos():
        # as `recentes` datas publicadas mais novas são sempre baixadas de novo
        refazer = force or publicados < recentes

        # 1) Cadastro: também serve para saber se a data-base já foi publicada
        arq_cad = RAW / "cadastro" / f"cadastro_{anomes}.parquet"
        if arq_cad.exists() and not refazer:
            n_cad = len(pd.read_parquet(arq_cad))
            log(f"{anomes} cadastro já existe ({n_cad} linhas)")
        else:
            cad = com_retentativa(baixar_cadastro, anomes)
            n_cad = len(cad)
            if n_cad == 0:
                log(f"{anomes} ainda não publicado, pulando")
                continue
            # desde dez/2026 a API não devolve as linhas de conglomerado (Td = 'C');
            # o SQL usa data/ref/ para o nome e o segmento (ver sql/02_universo.sql)
            if "Td" in cad and not (cad["Td"] == "C").any():
                log(f"{anomes} cadastro sem linhas de conglomerado: nomes vêm de data/ref/")
            salvar(cad, arq_cad)
            log(f"{anomes} cadastro salvo ({n_cad} linhas)")

        publicados += 1
        manifesto.append({"anomes": anomes, "arquivo": "cadastro", "linhas": n_cad})

        # 2) Valores de cada relatório do MVP
        for num, nome in RELATORIOS.items():
            arq = RAW / "valores" / nome / f"valores_{anomes}.parquet"
            if arq.exists() and not refazer:
                n = len(pd.read_parquet(arq))
                log(f"{anomes} {nome} já existe ({n} linhas)")
            else:
                df = com_retentativa(baixar_valores, anomes, num)
                n = len(df)
                if n == 0:
                    log(f"{anomes} {nome}: AVISO, relatório vazio")
                else:
                    salvar(df, arq)
                    log(f"{anomes} {nome} salvo ({n} linhas)")
            manifesto.append({"anomes": anomes, "arquivo": nome, "linhas": n})

    man = pd.DataFrame(manifesto)
    man["extraido_em"] = datetime.now().isoformat(timespec="seconds")
    RAW.mkdir(parents=True, exist_ok=True)
    man.to_csv(RAW / "manifesto_extracao.csv", index=False, encoding="utf-8-sig")
    return man


def main() -> None:
    parser = argparse.ArgumentParser(description="Extração do IF.data (BCB)")
    parser.add_argument("--force", action="store_true", help="baixa de novo tudo")
    parser.add_argument("--recentes", type=int, default=0,
                        help="baixa de novo as N datas-base publicadas mais recentes")
    args = parser.parse_args()

    log(f"Início: datas-base desde {DATA_INICIAL}, TipoInstituicao={TIPO_INSTITUICAO}, "
        f"relatórios={list(RELATORIOS.values())}")
    man = extrair(args.force, args.recentes)

    resumo = man.pivot(index="anomes", columns="arquivo", values="linhas").sort_index(ascending=False)
    print("\nResumo da extração (linhas por arquivo):")
    print(resumo.to_string())
    log(f"Fim. Manifesto em {RAW / 'manifesto_extracao.csv'}")


if __name__ == "__main__":
    main()
