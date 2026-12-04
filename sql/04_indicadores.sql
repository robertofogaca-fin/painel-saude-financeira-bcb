-- =====================================================================
-- 04 · INDICADORES: o que o app vai mostrar
--   - fluxos (lucro, despesas) em 12 meses = soma dos 4 últimos trimestres,
--     só quando os 4 existem (senão fica nulo, para não comparar coisa incompleta)
--   - médias de balanço = média entre a data-base e a mesma data do ano anterior
-- =====================================================================
CREATE OR REPLACE TABLE mart_indicadores AS
WITH base AS (
    SELECT
        f.*,
        count(lucro_liquido_trim)  OVER w4 AS n_trim_lucro,
        sum(lucro_liquido_trim)    OVER w4 AS lucro_12m,
        count(desp_operacionais_trim) OVER w4 AS n_trim_desp,
        sum(desp_operacionais_trim)   OVER w4 AS desp_operacionais_12m,
        lag(ativo_total, 4)        OVER wc AS ativo_total_a1,
        lag(patrimonio_liquido, 4) OVER wc AS pl_a1,
        lag(carteira_credito, 4)   OVER wc AS carteira_a1,
        lag(conta_pagamento_prepaga, 4) OVER wc AS conta_pagamento_a1,
        lag(ativo_total, 1)        OVER wc AS ativo_total_t1,
        lag(anomes, 4)             OVER wc AS anomes_a1,
        lag(indice_basileia, 1)    OVER wc AS basileia_t1,
        lag(indice_basileia, 2)    OVER wc AS basileia_t2,
        lag(indice_basileia, 3)    OVER wc AS basileia_t3
    FROM fct_conglomerado_trimestre f
    WINDOW wc AS (PARTITION BY cod_conglomerado ORDER BY anomes),
           w4 AS (PARTITION BY cod_conglomerado ORDER BY anomes
                  RANGE BETWEEN 99 PRECEDING AND CURRENT ROW)  -- 4 trimestres: de AAAAMM-99 até AAAAMM
)
SELECT
    anomes, data_base, cod_conglomerado, nome_conglomerado, nome_ip_lider, cnpj_ip_lider,
    segmento_prudencial, uf,
    -- porte
    ativo_total, patrimonio_liquido, carteira_credito, captacoes, rwa_total,
    -- solidez
    indice_basileia, indice_capital_principal, indice_capital_nivel1, razao_alavancagem,
    indice_imobilizacao,
    patrimonio_liquido / nullif(ativo_total, 0)                                     AS pl_sobre_ativo,
    -- resultado
    lucro_liquido_trim,
    CASE WHEN n_trim_lucro = 4 THEN lucro_12m END                                    AS lucro_12m,
    CASE WHEN n_trim_lucro = 4 AND anomes_a1 = anomes - 100
         THEN lucro_12m / nullif((patrimonio_liquido + pl_a1) / 2, 0) END            AS roe_12m,
    CASE WHEN n_trim_lucro = 4 AND anomes_a1 = anomes - 100
         THEN lucro_12m / nullif((ativo_total + ativo_total_a1) / 2, 0) END          AS roa_12m,
    -- eficiência (despesas de pessoal + administrativas sobre o ativo médio)
    CASE WHEN n_trim_desp = 4 AND anomes_a1 = anomes - 100
         THEN -desp_operacionais_12m / nullif((ativo_total + ativo_total_a1) / 2, 0) END AS custo_operacional_sobre_ativo_12m,
    res_transacoes_pagto_trim,
    -- crescimento
    ativo_total / nullif(ativo_total_t1, 0) - 1                                      AS cresc_ativo_tri,
    CASE WHEN anomes_a1 = anomes - 100 THEN ativo_total / nullif(ativo_total_a1, 0) - 1 END AS cresc_ativo_12m,
    CASE WHEN anomes_a1 = anomes - 100 THEN carteira_credito / nullif(carteira_a1, 0) - 1 END AS cresc_carteira_12m,
    -- alertas
    (indice_basileia < basileia_t1 AND basileia_t1 < basileia_t2 AND basileia_t2 < basileia_t3) AS alerta_basileia_3_quedas,
    (patrimonio_liquido < 0)                                                         AS alerta_pl_negativo,
    (n_trim_lucro = 4 AND lucro_12m < 0)                                             AS alerta_prejuizo_12m,
    -- Basileia acima de 100% costuma vir de RWA muito pequeno (IP com pouco risco
    -- de crédito): o número é verdadeiro, mas não é comparável com os demais
    (indice_basileia > 1)                                                            AS basileia_nao_comparavel,
    -- saldo de contas pré-pagas: saldo em conta de pagamento pré-paga (Res. BCB 80/2021).
    -- Só existe a partir de 03/2025. A cobertura por títulos públicos e recursos no BCB
    -- não é calculada: o relatório de Ativo do IF.data não separa essas contas.
    conta_pagamento_prepaga,
    conta_pagamento_prepaga / nullif(passivo_exigivel, 0)                            AS conta_pagamento_sobre_passivo,
    CASE WHEN anomes_a1 = anomes - 100
         THEN conta_pagamento_prepaga / nullif(conta_pagamento_a1, 0) - 1 END         AS cresc_conta_pagamento_12m
FROM base
WHERE ativo_total IS NOT NULL;  -- conglomerados recém-autorizados ainda sem balanço publicado

-- Medianas do segmento por data-base (para os cards da Visão Geral)
CREATE OR REPLACE TABLE mart_segmento AS
SELECT
    anomes,
    data_base,
    count(*)                                         AS n_conglomerados,
    sum(ativo_total)                                 AS ativo_total_segmento,
    median(indice_basileia)                          AS mediana_basileia,  -- mediana não é afetada pelos extremos
    median(roe_12m)                                  AS mediana_roe_12m,
    median(roa_12m)                                  AS mediana_roa_12m,
    median(pl_sobre_ativo)                           AS mediana_pl_sobre_ativo,
    median(custo_operacional_sobre_ativo_12m)        AS mediana_custo_operacional,
    sum(CASE WHEN alerta_prejuizo_12m THEN 1 ELSE 0 END) AS n_com_prejuizo_12m,
    sum(conta_pagamento_prepaga)                     AS conta_pagamento_segmento,
    count(*) FILTER (WHERE conta_pagamento_prepaga > 0) AS n_com_conta_pagamento,
    max(conta_pagamento_prepaga) / nullif(sum(conta_pagamento_prepaga), 0) AS participacao_maior_conta_pagamento
FROM mart_indicadores
GROUP BY 1, 2
ORDER BY 1;
