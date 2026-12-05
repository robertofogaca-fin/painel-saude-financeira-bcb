"""
Fase 2 · Extração do IF.data (Banco Central)

Desde nov/2026 a API Olinda do IF.data devolve erro 500. A extração passou a usar
os arquivos JSON que a própria página do IF.data usa (www3.bcb.gov.br/ifdata),
convertidos para o mesmo formato da API (ver src/fonte_site.py). O SQL não muda.

  - Datas-base no catálogo do site (hoje, 03/2025 em diante): baixadas do site.
  - Datas-base anteriores (09/2023 a 12/2024): vêm de data/historico/, versionado no
    repositório, com o que a API Olinda entregou quando funcionava.

Salva em Parquet:
  data/raw/cadastro/cadastro_AAAAMM.parquet
  data/raw/individual/individual_AAAAMM.parquet  (cadastro de todas as instituições individuais)
  data/raw/valores/<relatorio>/valores_AAAAMM.parquet
  data/raw/manifesto_extracao.csv   (o que foi baixado e quantas linhas)

Uso (na raiz do projeto, com o venv ativo):
  python src/extract_ifdata.py                 # baixa só o que ainda não existe
  python src/extract_ifdata.py --recentes 5    # baixa de novo as 5 datas mais recentes
                                               # (em dezembro o BCB republica os 4 trimestres anteriores)
  python src/extract_ifdata.py --force         # baixa de novo tudo
"""
from __future__ import annotations

import argparse
import json
import shutil
import time
import urllib.parse
import urllib.request
from datetime import datetime

import pandas as pd

from config import (CATALOGOS, DATA_INICIAL, ESPERA_BASE_S, HISTORICO, RAW, REF_CONGLOMERADOS,
                    RELATORIOS, SEGMENTO_IP_SITE, SITE_IFDATA, TENTATIVAS, TIMEOUT_S, TIPO_SITE,
                    TIPO_SITE_INDIVIDUAL)
from fonte_site import (achar_relatorio, contas_do_relatorio, converter_cadastro, converter_individual,
                        converter_valores, indexar_dados)


# ---------------------------------------------------------------- utilidades
def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def com_retentativa(func, *args, **kwargs):
    """Repete a chamada em caso de falha de rede, com espera crescente."""
    for tentativa in range(1, TENTATIVAS + 1):
        try:
            return func(*args, **kwargs)
        except Exception as erro:  # noqa: BLE001
            if tentativa == TENTATIVAS:
                raise
            espera = ESPERA_BASE_S * tentativa
            log(f"  falha ({type(erro).__name__}: {erro}); nova tentativa em {espera}s")
            time.sleep(espera)
    return None


def baixar_json(caminho: str):
    req = urllib.request.Request(SITE_IFDATA + caminho,
                                 headers={"User-Agent": "painel-saude-financeira-bcb (github.com/robertofogaca-fin)"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
        corpo = r.read()
    try:
        return json.loads(corpo)
    except ValueError:
        # o site responde "Erro interno" com status 200 quando o arquivo não existe
        raise RuntimeError(f"resposta não é JSON: {corpo[:80]!r}") from None


def baixar_arquivo(nome: str):
    return baixar_json("arquivos?nomeArquivo=" + urllib.parse.quote(nome, safe="/"))


def salvar(df: pd.DataFrame, caminho) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(caminho, index=False)


# ---------------------------------------------------------------- site
def catalogo() -> dict[int, list[dict]]:
    """{AAAAMM: arquivos} de todos os catálogos do site."""
    out = {}
    for nome in CATALOGOS:
        for db in com_retentativa(baixar_json, nome):
            out[int(db["dt"])] = db["files"]
    return out


def extrair_do_site(anomes: int, arquivos: list[dict]) -> dict[str, int]:
    """Baixa uma data-base do site e grava cadastro e relatórios. Devolve linhas por arquivo."""
    nomes = {f["f"].split("/")[-1]: f["f"] for f in arquivos}
    cad_prud, cad_indiv = f"cadastro{anomes}_{TIPO_SITE}.json", f"cadastro{anomes}_{TIPO_SITE_INDIVIDUAL}.json"
    for nome in (cad_prud, cad_indiv):
        if nome not in nomes:
            raise RuntimeError(f"{anomes}: catálogo sem {nome}")

    ref = pd.read_csv(REF_CONGLOMERADOS, dtype=str)
    json_indiv = com_retentativa(baixar_arquivo, nomes[cad_indiv])
    cadastro = converter_cadastro(com_retentativa(baixar_arquivo, nomes[cad_prud]), json_indiv,
                                  anomes, SEGMENTO_IP_SITE, dict(zip(ref.cod_conglomerado, ref.cnpj_lider)))
    individual = converter_individual(json_indiv, anomes)
    info = {i["id"]: i for i in com_retentativa(baixar_arquivo, nomes[f"info{anomes}.json"])}
    blocos = [com_retentativa(baixar_arquivo, caminho)
              for curto, caminho in sorted(nomes.items()) if curto.startswith(f"dados{anomes}_")]
    valores = indexar_dados(blocos)

    linhas = {"cadastro": len(cadastro), "individual": len(individual)}
    tabelas = {}
    for apelido, nome_rel in RELATORIOS.items():
        contas = contas_do_relatorio(achar_relatorio(arquivos, nome_rel, TIPO_SITE), info)
        df = converter_valores(valores, contas, anomes)
        if df.empty:
            raise RuntimeError(f"{anomes}: relatório {nome_rel} sem valores")
        tabelas[apelido] = df
        linhas[apelido] = len(df)

    # grava só no fim, para nunca deixar uma data-base pela metade
    salvar(cadastro, RAW / "cadastro" / f"cadastro_{anomes}.parquet")
    salvar(individual, RAW / "individual" / f"individual_{anomes}.parquet")
    for apelido, df in tabelas.items():
        salvar(df, RAW / "valores" / apelido / f"valores_{anomes}.parquet")
    return linhas


# ---------------------------------------------------------------- histórico
def copiar_historico(datas_site: set[int]) -> list[dict]:
    """Datas anteriores ao catálogo do site vêm de data/historico/ (versionado)."""
    manifesto = []
    for arq in sorted((HISTORICO / "cadastro").glob("cadastro_*.parquet")):
        anomes = int(arq.stem.split("_")[1])
        if anomes < DATA_INICIAL or anomes in datas_site:
            continue
        for origem in [arq, *sorted(HISTORICO.glob(f"valores/*/valores_{anomes}.parquet"))]:
            destino = RAW / origem.relative_to(HISTORICO)
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(origem, destino)
            manifesto.append({"anomes": anomes, "arquivo": origem.parent.name if origem != arq else "cadastro",
                              "linhas": len(pd.read_parquet(origem)), "fonte": "historico"})
    return manifesto


# ---------------------------------------------------------------- pipeline
def cadastro_atual(arq) -> bool:
    """Cadastro gravado no formato atual. Os anteriores a dez/2026 (vindos da API ou do
    histórico) não têm o tipo do líder (SegmentoLider) e são baixados de novo."""
    import pyarrow.parquet as pq
    return "SegmentoLider" in pq.read_schema(arq).names


def extrair(force: bool, recentes: int = 0) -> pd.DataFrame:
    cat = catalogo()
    datas = sorted((d for d in cat if d >= DATA_INICIAL), reverse=True)
    log(f"catálogo do site: {len(datas)} datas-base ({datas[-1]} a {datas[0]})" if datas
        else "catálogo do site vazio")

    manifesto = copiar_historico(set(datas))
    for pos, anomes in enumerate(datas):
        refazer = force or pos < recentes
        cad = RAW / "cadastro" / f"cadastro_{anomes}.parquet"
        existe = cad.exists() and cadastro_atual(cad) and (
            RAW / "individual" / f"individual_{anomes}.parquet").exists() and all(
            (RAW / "valores" / a / f"valores_{anomes}.parquet").exists() for a in RELATORIOS)
        if existe and not refazer:
            log(f"{anomes} já existe")
            continue
        log(f"{anomes} baixando do site")
        linhas = extrair_do_site(anomes, cat[anomes])
        log(f"{anomes} salvo: " + ", ".join(f"{k} {v}" for k, v in linhas.items()))
        manifesto += [{"anomes": anomes, "arquivo": k, "linhas": v, "fonte": "site"} for k, v in linhas.items()]

    man = pd.DataFrame(manifesto, columns=["anomes", "arquivo", "linhas", "fonte"])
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

    log(f"Início: datas-base desde {DATA_INICIAL}, relatórios={list(RELATORIOS)}")
    man = extrair(args.force, args.recentes)
    if not man.empty:
        print("\nResumo da extração (linhas por arquivo):")
        print(man.pivot_table(index="anomes", columns="arquivo", values="linhas", aggfunc="sum")
              .sort_index(ascending=False).to_string())
    log(f"Fim. Manifesto em {RAW / 'manifesto_extracao.csv'}")


if __name__ == "__main__":
    main()
