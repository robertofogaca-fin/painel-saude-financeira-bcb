-- =====================================================================
-- 01 · STAGING: lê os Parquet brutos, padroniza nomes e remove duplicatas
-- =====================================================================

-- Cadastro: uma linha por instituição/conglomerado por data-base
CREATE OR REPLACE TABLE stg_cadastro AS
SELECT DISTINCT
    CAST(regexp_extract(filename, '(\d{6})\.parquet$', 1) AS INTEGER) AS anomes,
    CodInst                    AS cod_inst,
    trim(NomeInstituicao)      AS nome_instituicao,
    Tcb                        AS tcb,
    Td                         AS td,
    SegmentoTb                 AS segmento_tb,
    Sr                         AS segmento_prudencial,
    Uf                         AS uf,
    Municipio                  AS municipio,
    Situacao                   AS situacao,
    CodConglomeradoFinanceiro  AS cod_conglomerado_financeiro,
    CodConglomeradoPrudencial  AS cod_conglomerado_prudencial,
    CnpjInstituicaoLider       AS cnpj_lider,
    -- tipo da instituição líder (código do IF.data: 41 = IP, 8 = banco múltiplo...). Vazio nas
    -- cooperativas. Só existe no cadastro extraído do site (dez/2026 em diante)
    SegmentoLider              AS segmento_lider
FROM read_parquet('{raw}/cadastro/*.parquet', filename = true, union_by_name = true);

-- Valores: formato longo, os 3 relatórios juntos
-- nome_coluna remove a fórmula que o BCB coloca após a quebra de linha, ex.:
--   'Índice de Basileia \n(n) = (e) / (j)'  ->  'Índice de Basileia'
CREATE OR REPLACE TABLE stg_valores AS
SELECT DISTINCT
    CAST(AnoMes AS INTEGER)                                   AS anomes,
    regexp_extract(filename, 'valores[\\/](\w+)[\\/]', 1)     AS relatorio,
    CodInst                                                   AS cod_inst,
    Conta                                                     AS conta,
    regexp_replace(trim(split_part(NomeColuna, chr(10), 1)), '\s+', ' ', 'g') AS nome_coluna,
    Saldo                                                     AS saldo
FROM read_parquet('{raw}/valores/*/*.parquet', filename = true, union_by_name = true);

-- Balancetes COSIF (documento 4010, individual): só as contas da cobertura do saldo de
-- contas pré-pagas (ver src/fonte_cosif.py). {cosif} vira read_parquet dos arquivos de
-- data/raw/cosif/ ou, se eles ainda não existem, uma tabela vazia.
CREATE OR REPLACE TABLE stg_cosif AS
SELECT DISTINCT
    CAST(anomes AS INTEGER) AS anomes,
    cnpj,
    conta,
    saldo
FROM {cosif};

-- Cadastro individual (tipo 1006): todas as instituições, com o CNPJ como código. Os valores
-- delas já estão em stg_valores (os arquivos de valores do IF.data trazem as duas visões)
CREATE OR REPLACE TABLE stg_individual AS
SELECT DISTINCT * FROM read_parquet('{raw}/individual/*.parquet', union_by_name = true);
