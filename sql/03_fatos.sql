-- =====================================================================
-- 03 · FATOS: uma linha por conglomerado por trimestre (formato largo), de TODO o sistema
--   (dim_conglomerado). O universo das IPs é o filtro universo_ip.
--   - nomes que mudaram com o COSIF 2.0 (2025) são unificados com COALESCE
--   - DRE e lucro vêm ACUMULADOS NO SEMESTRE: jun e dez = semestre inteiro.
--     O valor do trimestre é: mar/set = acumulado; jun/dez = acumulado - trimestre anterior
-- =====================================================================
CREATE OR REPLACE TABLE fct_conglomerado_trimestre AS
WITH v AS (
    SELECT s.*
    FROM stg_valores s
    JOIN dim_conglomerado d
      ON d.anomes = s.anomes AND d.cod_conglomerado = s.cod_inst
),
largo AS (
    SELECT
        anomes,
        cod_inst AS cod_conglomerado,
        -- Balanço (Resumo)
        max(saldo) FILTER (WHERE relatorio = 'resumo' AND nome_coluna = 'Ativo Total')         AS ativo_total,
        max(saldo) FILTER (WHERE relatorio = 'resumo' AND nome_coluna = 'Patrimônio Líquido')  AS patrimonio_liquido,
        max(saldo) FILTER (WHERE relatorio = 'resumo' AND nome_coluna = 'Captações')           AS captacoes,
        coalesce(
          max(saldo) FILTER (WHERE relatorio = 'resumo' AND nome_coluna = 'Carteira de Crédito'),
          max(saldo) FILTER (WHERE relatorio = 'resumo' AND nome_coluna = 'Carteira de Crédito Classificada')
        )                                                                                       AS carteira_credito,
        coalesce(
          max(saldo) FILTER (WHERE relatorio = 'resumo' AND nome_coluna = 'Passivo Exigível'),
          max(saldo) FILTER (WHERE relatorio = 'resumo' AND nome_coluna LIKE 'Passivo Circulante e Exigível%')
        )                                                                                       AS passivo_exigivel,
        max(saldo) FILTER (WHERE relatorio = 'resumo' AND nome_coluna = 'Lucro Líquido')       AS lucro_liquido_acum_sem,
        -- Passivo (relatório baixado a partir de 03/2025, quando o IF.data passou a vir do site)
        -- Conta de Pagamento Pré-Paga (COSIF 4193000009): saldo que os clientes mantêm na IP
        max(saldo) FILTER (WHERE relatorio = 'passivo' AND nome_coluna = 'Conta de Pagamento Pré-Paga') AS conta_pagamento_prepaga,
        -- Capital
        max(saldo) FILTER (WHERE relatorio = 'capital' AND nome_coluna = 'Índice de Basileia')          AS indice_basileia,
        max(saldo) FILTER (WHERE relatorio = 'capital' AND nome_coluna = 'Índice de Capital Principal') AS indice_capital_principal,
        max(saldo) FILTER (WHERE relatorio = 'capital' AND nome_coluna = 'Índice de Capital Nível I')   AS indice_capital_nivel1,
        max(saldo) FILTER (WHERE relatorio = 'capital' AND nome_coluna = 'Razão de Alavancagem')        AS razao_alavancagem,
        max(saldo) FILTER (WHERE relatorio = 'capital' AND nome_coluna = 'Índice de Imobilização')      AS indice_imobilizacao,
        max(saldo) FILTER (WHERE relatorio = 'capital' AND nome_coluna = 'Ativos Ponderados pelo Risco (RWA)') AS rwa_total,
        max(saldo) FILTER (WHERE relatorio = 'capital' AND nome_coluna = 'Patrimônio de Referência para Comparação com o RWA') AS patrimonio_referencia,
        -- DRE (acumulado no semestre)
        max(saldo) FILTER (WHERE relatorio = 'dre' AND nome_coluna = 'Despesas de Pessoal')            AS desp_pessoal_acum_sem,
        max(saldo) FILTER (WHERE relatorio = 'dre' AND nome_coluna = 'Despesas Administrativas')       AS desp_adm_acum_sem,
        max(saldo) FILTER (WHERE relatorio = 'dre' AND nome_coluna = 'Resultado com Transações de Pagamento') AS res_transacoes_pagto_acum_sem -- existe a partir de 2025
    FROM v
    GROUP BY 1, 2
),
com_anterior AS (
    SELECT
        l.*,
        p.lucro_liquido_acum_sem        AS lucro_ant,
        p.desp_pessoal_acum_sem         AS pessoal_ant,
        p.desp_adm_acum_sem             AS adm_ant,
        p.res_transacoes_pagto_acum_sem AS transacoes_ant
    FROM largo l
    LEFT JOIN largo p
      ON p.cod_conglomerado = l.cod_conglomerado
     AND p.anomes = l.anomes - 3            -- 202606 -> 202603 ; 202512 -> 202509
)
SELECT
    d.nome_conglomerado, d.nome_ip_lider, d.cnpj_ip_lider, d.segmento_prudencial, d.uf,
    d.grupo, d.universo_ip, d.tcb,
    c.* EXCLUDE (lucro_ant, pessoal_ant, adm_ant, transacoes_ant),
    make_date(c.anomes // 100, c.anomes % 100, 1) + INTERVAL 1 MONTH - INTERVAL 1 DAY AS data_base,
    CASE WHEN c.anomes % 100 IN (3, 9) THEN c.lucro_liquido_acum_sem
         ELSE c.lucro_liquido_acum_sem - c.lucro_ant END                    AS lucro_liquido_trim,
    CASE WHEN c.anomes % 100 IN (3, 9) THEN c.desp_pessoal_acum_sem + c.desp_adm_acum_sem
         ELSE (c.desp_pessoal_acum_sem + c.desp_adm_acum_sem) - (c.pessoal_ant + c.adm_ant) END
                                                                            AS desp_operacionais_trim,
    CASE WHEN c.anomes % 100 IN (3, 9) THEN c.res_transacoes_pagto_acum_sem
         ELSE c.res_transacoes_pagto_acum_sem - c.transacoes_ant END        AS res_transacoes_pagto_trim
FROM com_anterior c
JOIN dim_conglomerado d
  ON d.anomes = c.anomes AND d.cod_conglomerado = c.cod_conglomerado;

-- =====================================================================
-- Cobertura do saldo de contas pré-pagas, pelo balancete COSIF individual da IP
-- (Res. BCB 80/2021: o saldo deve estar em espécie no BCB ou em títulos públicos).
--   estrito:  contas específicas da norma (CCME no BCB + títulos vinculados)
--   ampliado: soma as compromissadas, que a norma admite sob condições (art. 22, §3º),
--             mas que o balancete não separa do restante da liquidez da IP
-- A Conta PI (1.4.2.06.00) fica FORA das duas leituras: o saldo dela não conta para a
-- exigência (art. 22, §2º: a espécie fica na CCME; Voto 297/2021-BCB, §11).
-- =====================================================================
CREATE OR REPLACE TABLE fct_cobertura_ip AS
SELECT
    anomes,
    cnpj,
    max(saldo) FILTER (WHERE conta = '4193000009')                          AS prepago_ip,
    max(saldo) FILTER (WHERE conta = '3096600002')                          AS prepago_str_ip,
    coalesce(max(saldo) FILTER (WHERE conta = '1420200001'), 0)
      + coalesce(max(saldo) FILTER (WHERE conta = '1362500003'), 0)         AS recursos_estritos,
    coalesce(max(saldo) FILTER (WHERE conta = '1420200001'), 0)
      + coalesce(max(saldo) FILTER (WHERE conta = '1362500003'), 0)
      + coalesce(max(saldo) FILTER (WHERE conta = '1211000001'), 0)         AS recursos_ampliados
FROM stg_cosif
GROUP BY 1, 2;
