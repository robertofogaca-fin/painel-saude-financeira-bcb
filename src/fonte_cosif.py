"""
Leitura dos balancetes COSIF do BCB (sem acesso à rede).

O arquivo AAAAMMSOCIEDADES.csv.zip, da página Balancetes e Balanços Patrimoniais,
traz o balancete individual (documento 4010) de cada instituição, inclusive das IPs.
Aqui ficam só as contas usadas na cobertura do saldo de contas pré-pagas
(config.CONTAS_COSIF), em formato longo: anomes, cnpj, conta, saldo.
"""
from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import pandas as pd

COLUNAS = ["anomes", "cnpj", "conta", "saldo"]


def ler_zip(conteudo: bytes, contas) -> pd.DataFrame:
    """Lê o .csv.zip do BCB e devolve as contas pedidas do documento 4010."""
    with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
        nome = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        texto = z.read(nome).decode("latin-1")
    return ler_csv(texto, contas)


def ler_csv(texto: str, contas) -> pd.DataFrame:
    """O CSV tem 3 linhas de cabeçalho livre antes da linha '#DATA_BASE;DOCUMENTO;...'."""
    linhas = texto.splitlines()
    inicio = next(i for i, l in enumerate(linhas) if l.startswith("#DATA_BASE"))
    df = pd.read_csv(io.StringIO("\n".join(linhas[inicio:])), sep=";", dtype=str,
                     keep_default_na=False)
    df = df.rename(columns={"#DATA_BASE": "DATA_BASE"})
    df = df[(df["DOCUMENTO"] == "4010") & df["CONTA"].isin(list(contas))]
    return pd.DataFrame({
        "anomes": df["DATA_BASE"].astype(int),
        "cnpj": df["CNPJ"].str.strip().str.zfill(8),
        "conta": df["CONTA"],
        "saldo": df["SALDO"].str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
                            .astype(float),
    }, columns=COLUNAS).reset_index(drop=True)


def datas_da_lista(lista: dict, inicio: int) -> dict[int, str]:
    """Da resposta da API de documentos do site do BCB, pega as datas-base trimestrais
    (mar, jun, set, dez) a partir de `inicio`: {anomes: caminho do arquivo}."""
    datas = {}
    for doc in lista.get("conteudo", []):
        m = re.match(r"(\d{6})SOCIEDADES\.csv\.zip$", doc.get("Nome", ""), re.IGNORECASE)
        if not m:
            continue
        anomes = int(m.group(1))
        if anomes >= inicio and anomes % 100 in (3, 6, 9, 12):
            datas[anomes] = doc["Url"]
    return dict(sorted(datas.items(), reverse=True))


def sql_fonte(raw: Path) -> str:
    """Trecho SQL que lê os balancetes salvos em data/raw/cosif/. Sem arquivos (ainda não
    extraídos), devolve uma tabela vazia: o painel funciona, só sem a cobertura."""
    if any((raw / "cosif").glob("cosif_*.parquet")):
        return f"read_parquet('{(raw / 'cosif').as_posix()}/cosif_*.parquet')"
    return ("(SELECT NULL::INTEGER AS anomes, NULL::VARCHAR AS cnpj, NULL::VARCHAR AS conta, "
            "NULL::DOUBLE AS saldo WHERE false)")
