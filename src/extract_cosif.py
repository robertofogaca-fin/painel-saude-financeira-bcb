"""
Extração dos balancetes COSIF (documento 4010) das IPs, para a cobertura do saldo
de contas pré-pagas.

Fonte: arquivo AAAAMMSOCIEDADES.csv.zip da página Balancetes e Balanços Patrimoniais
do BCB (www.bcb.gov.br/estabilidadefinanceira/balancetesbalancospatrimoniais), que
traz o balancete individual de cada instituição, inclusive das IPs. Ficam só as
contas de config.CONTAS_COSIF e só as datas-base trimestrais a partir de 03/2025
(config.INICIO_COBERTURA): antes disso o arquivo vem no COSIF antigo, sem essas contas.

O BCB publica os balancetes do trimestre de uma vez (31/05, 31/08, 30/11 e 31/03),
às vezes antes do IF.data. A data-base só aparece no painel quando o IF.data dela
também estiver publicado.

Salva em data/raw/cosif/cosif_AAAAMM.parquet (fora do Git, no cache do Actions).

Uso (na raiz do projeto, com o venv ativo):
  python src/extract_cosif.py                 # baixa só o que ainda não existe
  python src/extract_cosif.py --recentes 2    # baixa de novo as 2 datas mais recentes
  python src/extract_cosif.py --force         # baixa de novo tudo
"""
from __future__ import annotations

import argparse
import json
import urllib.request

from config import (CONTAS_COSIF, DATA_INICIAL, INICIO_COBERTURA, LISTA_BALANCETES, RAW, SITE_BCB,
                    TIMEOUT_S)
from extract_ifdata import com_retentativa, log, salvar
from fonte_cosif import datas_da_lista, ler_zip

PASTA = RAW / "cosif"
CABECALHO = {"User-Agent": "painel-saude-financeira-bcb (github.com/robertofogaca-fin)"}


def baixar(caminho: str) -> bytes:
    req = urllib.request.Request(SITE_BCB + caminho, headers=CABECALHO)
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
        return r.read()


def extrair(force: bool = False, recentes: int = 0) -> list[tuple[int, int, int]]:
    lista = json.loads(com_retentativa(baixar, LISTA_BALANCETES))
    datas = datas_da_lista(lista, max(DATA_INICIAL, INICIO_COBERTURA))
    if not datas:
        raise SystemExit("A lista de balancetes do BCB veio vazia: nada foi alterado.")
    log(f"balancetes no site do BCB: {len(datas)} datas-base trimestrais "
        f"({min(datas)} a {max(datas)})")
    feitos = []
    for pos, (anomes, url) in enumerate(datas.items()):
        arq = PASTA / f"cosif_{anomes}.parquet"
        if arq.exists() and not (force or pos < recentes):
            continue
        df = ler_zip(com_retentativa(baixar, url), CONTAS_COSIF)
        if df.empty:
            log(f"{anomes} sem as contas da cobertura no arquivo: ignorado")
            continue
        salvar(df, arq)
        n_prepago = int((df["conta"] == "4193000009").sum())
        feitos.append((anomes, len(df), n_prepago))
        log(f"{anomes} salvo: {len(df)} linhas, {n_prepago} instituições com conta pré-paga")
    return feitos


def main() -> None:
    parser = argparse.ArgumentParser(description="Extração dos balancetes COSIF (BCB)")
    parser.add_argument("--force", action="store_true", help="baixa de novo tudo")
    parser.add_argument("--recentes", type=int, default=0,
                        help="baixa de novo as N datas-base mais recentes")
    args = parser.parse_args()
    feitos = extrair(args.force, args.recentes)
    log(f"Fim: {len(feitos)} data(s)-base baixada(s). Arquivos em {PASTA}")


if __name__ == "__main__":
    main()
