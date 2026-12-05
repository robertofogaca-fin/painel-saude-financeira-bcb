"""
Conversão dos arquivos JSON do site do IF.data para o formato da antiga API Olinda.

A página www3.bcb.gov.br/ifdata lê:
  - um catálogo (rest/relatorios2025a2030): datas-base e, para cada uma, a lista de
    arquivos, incluindo a definição de cada relatório ("trel": colunas e subcolunas);
  - rest/arquivos?nomeArquivo=...:
      cadastroAAAAMM_<tipo>.json  uma linha por instituição, campos c0..c37
      infoAAAAMM.json            uma linha por coluna: id, nome (n), fórmula COSIF (d) e
                                 o código da conta (lid), o mesmo "Conta" da API Olinda
      dadosAAAAMM_<n>.json       valores: {"e": entidade, "v": [{"i": conta, "v": saldo}]}

As funções daqui não acessam a rede: recebem o JSON já lido e devolvem DataFrames com
as mesmas colunas que a API Olinda devolvia. Assim o SQL do pipeline não muda.
Conferido em 06/2026: contas, nomes das colunas e saldos idênticos aos da API Olinda.
"""
from __future__ import annotations

import pandas as pd

# Campos do cadastro do site (tipo 1009), identificados comparando com a API Olinda
CAMPOS_CADASTRO = {
    "c0": "CodInst",           # id da entidade, o mesmo dos arquivos de dados (vira CNPJ ou C00xxxxx).
                               # Não usar c33: em algumas datas-base ele traz o conglomerado sem o "C"
    "c2": "NomeInstituicao",
    "c3": "Tcb",
    "c4": "Td",                # I = instituição independente, C = conglomerado
    "c6": "Tc",
    "c10": "Uf",
    "c11": "Municipio",
    "c12": "Sr",
    "c14": "CodConglomeradoFinanceiro",
    "c29": "SegmentoLider",    # segmento da instituição líder; 41 = Instituição de Pagamento
}



def codigo_entidade(e: int) -> str:
    """Código da entidade nos arquivos de dados -> código do cadastro.
    Conglomerados vêm somados a 1.000.000.000 (1000080099 -> C0080099)."""
    e = int(e)
    return f"C{e - 1_000_000_000:07d}" if e >= 1_000_000_000 else f"{e:08d}"


CAMPOS_INDIVIDUAL = {   # cadastro do tipo 1006 (instituições individuais)
    "c0": "CodInst",           # CNPJ sem os zeros à esquerda. O c33 traz o mesmo CNPJ, mas só
                               # existe a partir de 12/2024 (até 09/2024 o cadastro tem c0..c31)
    "c2": "NomeInstituicao",
    "c8": "Segmento",          # 41 = Instituição de Pagamento
    "c10": "Uf",
    "c11": "Municipio",
    "c12": "Sr",
    "c15": "CodConglomeradoPrudencial",
    "c37": "Ativo",            # só existe a partir de 12/2024 e só vem preenchido a partir de 2025
}
OPCIONAIS_INDIVIDUAL = {"c37"}


def _campos(registros: list[dict], campos: dict[str, str], origem: str,
            opcionais: set[str] = frozenset()) -> pd.DataFrame:
    df = pd.DataFrame(registros)
    for c in opcionais - set(df.columns):
        df[c] = None
    faltando = set(campos) - set(df.columns)
    if faltando:
        raise ValueError(f"cadastro {origem} do site sem os campos {sorted(faltando)}: o formato mudou")
    return df[list(campos)].rename(columns=campos)


def escolher_lideres(prud: pd.DataFrame, indiv: pd.DataFrame, segmento_ip: str,
                     lideres_conhecidos: dict[str, str]) -> pd.DataFrame:
    """IP líder de cada conglomerado liderado por IP: uma linha (conglomerado, IP).

    O site não informa o líder. Ordem de escolha:
      1. o líder já conhecido (data/ref, vindo da API Olinda), se ainda for membro;
      2. a única IP do conglomerado (caso de quase todos);
      3. a IP com maior ativo, quando há mais de uma e o líder é desconhecido.
    """
    alvos = prud.loc[prud["SegmentoLider"].astype(str) == segmento_ip, "CodInst"]
    ips = indiv[(indiv["Segmento"].astype(str) == segmento_ip)
                & indiv["CodConglomeradoPrudencial"].isin(alvos)].copy()
    ips["Ativo"] = pd.to_numeric(ips["Ativo"], errors="coerce")
    escolhidos = []
    for cod, membros in ips.groupby("CodConglomeradoPrudencial"):
        conhecido = lideres_conhecidos.get(cod)
        if conhecido in set(membros["CodInst"]):
            escolhidos.append(membros[membros["CodInst"] == conhecido].iloc[0])
        else:
            escolhidos.append(membros.sort_values("Ativo", ascending=False).iloc[0])
    return pd.DataFrame(escolhidos)


def codigo_conglomerado(cod) -> str | None:
    """Código de conglomerado prudencial sempre no formato C00xxxxx.
    Em algumas datas-base o site traz 00083670 no lugar de C0083670."""
    cod = str(cod or "").strip()
    if not cod:
        return None
    return cod if cod.startswith("C") else "C" + cod.zfill(8)[1:]


def converter_cadastro(prudencial: list[dict], individual: list[dict], anomes: int,
                       segmento_ip: str, lideres_conhecidos: dict[str, str] | None = None) -> pd.DataFrame:
    """Cadastros do site -> colunas do IfDataCadastro, na mesma estrutura da API Olinda:
    uma linha por conglomerado/instituição independente (visão prudencial) e, para os
    conglomerados liderados por IP, uma linha da IP líder apontando para o conglomerado.
    É essa linha que a regra do universo (sql/02_universo.sql) procura."""
    prud = _campos(prudencial, CAMPOS_CADASTRO, "prudencial (1009)")
    prud["CodInst"] = prud["CodInst"].map(codigo_entidade)
    indiv = _campos(individual, CAMPOS_INDIVIDUAL, "individual (1006)", OPCIONAIS_INDIVIDUAL)
    indiv["CodInst"] = indiv["CodInst"].astype(str).str.strip().str.zfill(8)
    indiv["CodConglomeradoPrudencial"] = indiv["CodConglomeradoPrudencial"].map(codigo_conglomerado)
    lideres = escolher_lideres(prud, indiv, segmento_ip, lideres_conhecidos or {})
    lider_de = dict(zip(lideres["CodConglomeradoPrudencial"], lideres["CodInst"]))

    # SegmentoLider (tipo da instituição líder) fica: é o que separa bancos, cooperativas,
    # IPs etc. na visão de todo o sistema (sql/02_universo.sql, dim_conglomerado)
    congl = prud.assign(
        SegmentoTb=None, Situacao="A", CodConglomeradoPrudencial=prud["CodInst"],
        CnpjInstituicaoLider=prud["CodInst"].map(lider_de))
    ips = pd.DataFrame({
        "CodInst": lideres["CodInst"], "NomeInstituicao": lideres["NomeInstituicao"],
        "Tcb": None, "Td": "I", "Tc": None, "Uf": lideres["Uf"], "Municipio": lideres["Municipio"],
        "Sr": lideres["Sr"], "CodConglomeradoFinanceiro": None,
        "SegmentoTb": "Instituição de Pagamento", "Situacao": "A", "SegmentoLider": segmento_ip,
        "CodConglomeradoPrudencial": lideres["CodConglomeradoPrudencial"],
        "CnpjInstituicaoLider": lideres["CodInst"],
    })
    df = pd.concat([congl, ips], ignore_index=True)
    df["Data"] = anomes
    df["Fonte"] = "site"
    return df


CAMPOS_ENTIDADE_INDIVIDUAL = {   # cadastro individual guardado inteiro (visão individual do app)
    "c0": "cnpj", "c2": "nome", "c3": "tcb", "c8": "tipo_instituicao", "c10": "uf",
    "c11": "municipio", "c12": "segmento_prudencial", "c15": "cod_conglomerado_prudencial",
    "c22": "nome_conglomerado_prudencial",
}


def converter_individual(individual: list[dict], anomes: int) -> pd.DataFrame:
    """Cadastro do tipo 1006 inteiro: uma linha por instituição individual (bancos, IPs,
    cooperativas, financeiras...). Os valores delas já vêm nos arquivos de valores, com o
    CNPJ como código. tipo_instituicao usa os códigos do filtro "TI" do IF.data (41 = IP)."""
    df = _campos(individual, CAMPOS_ENTIDADE_INDIVIDUAL, "individual (1006)").replace({"": None})
    df["cnpj"] = df["cnpj"].astype(str).str.strip().str.zfill(8)
    df["cod_conglomerado_prudencial"] = df["cod_conglomerado_prudencial"].map(codigo_conglomerado)
    df.insert(0, "anomes", anomes)
    return df.drop_duplicates("cnpj").reset_index(drop=True)


def contas_do_relatorio(trel: dict, info: dict[int, dict]) -> dict[str, dict]:
    """Contas (código -> linha do info) das colunas e subcolunas de um relatório.
    Ignora as colunas de cadastro (nome, UF, ...), que têm código de conta < 1000."""
    out: dict[str, dict] = {}

    def visitar(colunas):
        for c in colunas:
            i = info.get(c.get("ifd"))
            if i is not None and (i.get("lid") or 0) >= 1000:
                out[str(i["lid"])] = i
            visitar(c.get("sc") or [])

    visitar(trel.get("c") or [])
    return out


def achar_relatorio(arquivos: list[dict], nome: str, tipo: int) -> dict:
    """Definição ("trel") do relatório com esse nome para o tipo de instituição."""
    for f in arquivos:
        t = f.get("trel")
        if t and t.get("n", "").strip() == nome and any(s.get("id") == tipo for s in t.get("s", [])):
            return t
    raise ValueError(f"relatório '{nome}' (tipo {tipo}) não está no catálogo: o formato mudou")


def indexar_dados(blocos: list[dict]) -> dict[tuple[str, str], float]:
    """Arquivos dadosAAAAMM_<n>.json -> {(código da entidade, conta): saldo}."""
    valores: dict[tuple[str, str], float] = {}
    for bloco in blocos:
        for ent in bloco.get("values", []):
            cod = codigo_entidade(ent["e"])
            for item in ent.get("v", []):
                valores[(cod, str(item["i"]))] = item["v"]
    return valores


def converter_valores(valores: dict[tuple[str, str], float], contas: dict[str, dict],
                      anomes: int) -> pd.DataFrame:
    """Valores de um relatório -> colunas do IfDataValores (AnoMes, CodInst, Conta, ...)."""
    linhas = [
        {"AnoMes": anomes, "CodInst": cod, "Conta": conta, "NomeColuna": contas[conta]["n"],
         "DescricaoColuna": contas[conta].get("d"), "Saldo": saldo}
        for (cod, conta), saldo in valores.items() if conta in contas
    ]
    df = pd.DataFrame(linhas, columns=["AnoMes", "CodInst", "Conta", "NomeColuna",
                                       "DescricaoColuna", "Saldo"])
    df["Saldo"] = pd.to_numeric(df["Saldo"], errors="coerce")
    return df
