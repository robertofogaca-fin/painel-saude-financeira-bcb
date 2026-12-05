-- =====================================================================
-- 05 · DEMONSTRATIVOS: balanço e DRE resumidos de qualquer empresa, nas duas visões
--   - Conglomerado: conglomerados prudenciais e instituições independentes (dim_conglomerado)
--   - Individual:   cada instituição autorizada, pelo CNPJ (stg_individual)
--   Alimenta a página "Comparar empresas" e a visão das IPs individuais.
--
--   Balanço (Resumo e Passivo do IF.data): saldos, toda a série.
--   DRE (relatório Demonstração de Resultado): só a partir de 03/2025, no formato do
--   COSIF 2.0; até 12/2024 as linhas eram outras e não são comparáveis.
--   Lucro líquido (Resumo): toda a série, para o ROE das IPs individuais.
--   Os valores de resultado vêm ACUMULADOS NO SEMESTRE (como em 03_fatos.sql): o trimestre
--   é mar/set = acumulado; jun/dez = acumulado - trimestre anterior. 12 meses = soma dos 4
--   últimos trimestres, só quando os 4 existem.
-- =====================================================================

CREATE OR REPLACE TABLE dim_entidade AS
SELECT anomes, 'Conglomerado' AS visao, cod_conglomerado AS cod, nome_conglomerado AS nome,
       grupo, segmento_prudencial, cod_conglomerado, nome_conglomerado, cnpj_ip_lider
FROM dim_conglomerado
UNION ALL
SELECT anomes, 'Individual', cnpj, nome, grupo_do_tipo(tipo_instituicao, tcb), segmento_prudencial,
       cod_conglomerado_prudencial, nome_conglomerado_prudencial, NULL
FROM stg_individual;

-- Linhas do resumo: (bloco, ordem, item, relatório, nome da coluna no IF.data, desde)
-- Nomes antigos (até 2024) e novos de uma mesma linha entram com o mesmo item.
CREATE OR REPLACE TABLE ref_itens AS
SELECT * FROM (VALUES
    ('Balanço',   1, 'Ativo total',                              'resumo',  'Ativo Total',                                   0),
    ('Balanço',   2, 'Carteira de crédito',                      'resumo',  'Carteira de Crédito',                           0),
    ('Balanço',   2, 'Carteira de crédito',                      'resumo',  'Carteira de Crédito Classificada',              0),
    ('Balanço',   3, 'Títulos e valores mobiliários',            'resumo',  'Títulos e Valores Mobiliários',                 0),
    ('Balanço',   4, 'Passivo exigível',                         'resumo',  'Passivo Exigível',                              0),
    ('Balanço',   4, 'Passivo exigível',                         'resumo',  'Passivo Circulante e Exigível%',                0),
    ('Balanço',   5, 'Captações',                                'resumo',  'Captações',                                     0),
    ('Balanço',   6, 'Conta de pagamento pré-paga',              'passivo', 'Conta de Pagamento Pré-Paga',                   202503),
    ('Balanço',   7, 'Patrimônio líquido',                       'resumo',  'Patrimônio Líquido',                            0),
    ('DRE',       1, 'Rendas de operações de crédito',           'dre',     'Rendas de Operações de Crédito',                202503),
    ('DRE',       2, 'Rendas de títulos e valores mobiliários',  'dre',     'Rendas de Títulos e Valores Mobiliários',       202503),
    ('DRE',       3, 'Rendas de aplicações interfinanceiras',    'dre',     'Rendas de Aplicações Interfinanceiras de Liquidez', 202503),
    ('DRE',       4, 'Despesas de captações',                    'dre',     'Despesas de Captações',                         202503),
    ('DRE',       5, 'Resultado com perda esperada',             'dre',     'Resultado com Perda Esperada',                  202503),
    ('DRE',       6, 'Resultado de intermediação financeira',    'dre',     'Resultado de Intermediação Financeira',         202503),
    ('DRE',       7, 'Serviços por transações de pagamento',     'dre',     'Resultado com Serviços por Transações de Pagamento', 202503),
    ('DRE',       8, 'Resultado com transações de pagamento',    'dre',     'Resultado com Transações de Pagamento',         202503),
    ('DRE',       9, 'Tarifas bancárias',                        'dre',     'Rendas de Tarifas Bancárias',                   202503),
    ('DRE',      10, 'Outras rendas de serviços',                'dre',     'Outras Rendas de Prestação de Serviços',        202503),
    ('DRE',      11, 'Despesas de pessoal',                      'dre',     'Despesas de Pessoal',                           202503),
    ('DRE',      12, 'Despesas administrativas',                 'dre',     'Despesas Administrativas',                      202503),
    ('DRE',      13, 'Despesas tributárias',                     'dre',     'Despesas Tributárias',                          202503),
    ('DRE',      14, 'Resultado de participações',               'dre',     'Resultado de Participações',                    202503),
    ('DRE',      15, 'Outras receitas e despesas (total)',       'dre',     'Outras Receitas / Despesas',                    202503),
    ('DRE',      16, 'Resultado antes de tributos e participações', 'dre',  'Resultado antes da Tributação e Participações', 202503),
    ('DRE',      17, 'IR e CSLL',                                'dre',     'Imposto de Renda e Contribuição Social',        202503),
    ('DRE',      18, 'Participações no lucro',                   'dre',     'Participações no Lucro',                        202503),
    ('DRE',      19, 'Lucro líquido',                            'dre',     'Lucro Líquido',                                 202503),
    ('Resultado', 1, 'Lucro líquido',                            'resumo',  'Lucro Líquido',                                 0)
) t(bloco, ordem, item, relatorio, padrao, desde);

CREATE OR REPLACE TABLE mart_demonstrativos AS
WITH v AS (
    SELECT s.anomes, s.cod_inst, r.bloco, r.ordem, r.item, max(s.saldo) AS valor
    FROM stg_valores s
    JOIN ref_itens r ON r.relatorio = s.relatorio AND s.nome_coluna LIKE r.padrao
                    AND s.anomes >= r.desde
    GROUP BY ALL
),
e AS (
    SELECT e.anomes, e.visao, e.cod, v.bloco, v.ordem, v.item, v.valor
    FROM v JOIN dim_entidade e ON e.anomes = v.anomes AND e.cod = v.cod_inst
),
trim AS (
    SELECT *,
        CASE WHEN bloco = 'Balanço'          THEN valor
             WHEN anomes % 100 IN (3, 9)     THEN valor
             WHEN lag(anomes) OVER w = anomes - 3 THEN valor - lag(valor) OVER w
        END AS valor_trimestre
    FROM e
    WINDOW w AS (PARTITION BY visao, cod, bloco, item ORDER BY anomes)
)
SELECT
    anomes, visao, cod, bloco, ordem, item,
    valor,                                   -- saldo ou acumulado no semestre, como publicado
    valor_trimestre,
    CASE WHEN bloco = 'Balanço' THEN valor
         WHEN count(valor_trimestre) OVER w4 = 4 THEN sum(valor_trimestre) OVER w4 END AS valor_12m
FROM trim
WINDOW w4 AS (PARTITION BY visao, cod, bloco, item ORDER BY anomes
              RANGE BETWEEN 99 PRECEDING AND CURRENT ROW)
ORDER BY anomes, visao, cod, bloco, ordem;

-- Empresas que têm algum valor (para a lista de seleção do app)
CREATE OR REPLACE TABLE mart_entidades AS
SELECT e.*
FROM dim_entidade e
WHERE EXISTS (SELECT 1 FROM mart_demonstrativos d
              WHERE d.anomes = e.anomes AND d.visao = e.visao AND d.cod = e.cod);

-- =====================================================================
-- IPs na visão individual: cada instituição de pagamento, mesmo dentro de grupo bancário
-- (Getnet, Cielo, Rede...), com o conglomerado a que pertence
-- =====================================================================
CREATE OR REPLACE TABLE mart_ip_individual AS
WITH ip AS (
    SELECT * FROM mart_entidades WHERE visao = 'Individual' AND grupo = 'Instituições de pagamento'
),
d AS (
    SELECT anomes, cod,
        max(valor)      FILTER (WHERE item = 'Ativo total')                    AS ativo_total,
        max(valor)      FILTER (WHERE item = 'Patrimônio líquido')             AS patrimonio_liquido,
        max(valor)      FILTER (WHERE item = 'Conta de pagamento pré-paga')    AS conta_pagamento_prepaga,
        max(valor_trimestre) FILTER (WHERE bloco = 'Resultado')                AS lucro_liquido_trim,
        max(valor_12m)  FILTER (WHERE bloco = 'Resultado')                     AS lucro_12m,
        max(valor_12m)  FILTER (WHERE item = 'Resultado com transações de pagamento') AS res_transacoes_pagto_12m,
        max(valor_12m)  FILTER (WHERE item = 'Despesas de pessoal')            AS desp_pessoal_12m,
        max(valor_12m)  FILTER (WHERE item = 'Despesas administrativas')       AS desp_adm_12m
    FROM mart_demonstrativos WHERE visao = 'Individual'
    GROUP BY 1, 2
),
j AS (
    SELECT ip.anomes, ip.cod AS cnpj, ip.nome, ip.segmento_prudencial, ip.cod_conglomerado,
           ip.nome_conglomerado, d.* EXCLUDE (anomes, cod),
           lag(d.patrimonio_liquido, 4) OVER w AS pl_a1, lag(d.ativo_total, 4) OVER w AS ativo_a1,
           lag(ip.anomes, 4) OVER w AS anomes_a1
    FROM ip JOIN d ON d.anomes = ip.anomes AND d.cod = ip.cod
    WINDOW w AS (PARTITION BY ip.cod ORDER BY ip.anomes)
)
SELECT
    j.anomes,
    make_date(j.anomes // 100, j.anomes % 100, 1) + INTERVAL 1 MONTH - INTERVAL 1 DAY AS data_base,
    j.cnpj, j.nome, j.segmento_prudencial, j.cod_conglomerado, j.nome_conglomerado,
    -- a IP lidera o próprio conglomerado (está no painel das IPs)?
    EXISTS (SELECT 1 FROM dim_conglomerado_ip l
            WHERE l.anomes = j.anomes AND l.cnpj_ip_lider = j.cnpj)                 AS lidera_conglomerado,
    j.ativo_total, j.patrimonio_liquido, j.lucro_liquido_trim, j.lucro_12m,
    CASE WHEN j.anomes_a1 = j.anomes - 100
         THEN j.lucro_12m / nullif((j.patrimonio_liquido + j.pl_a1) / 2, 0) END    AS roe_12m,
    CASE WHEN j.anomes_a1 = j.anomes - 100
         THEN j.ativo_total / nullif(j.ativo_a1, 0) - 1 END                         AS cresc_ativo_12m,
    j.res_transacoes_pagto_12m,
    -(j.desp_pessoal_12m + j.desp_adm_12m)                                          AS custo_operacional_12m,
    j.conta_pagamento_prepaga,
    c.prepago_ip,
    CASE WHEN c.prepago_ip > 0 THEN c.recursos_estritos / c.prepago_ip END          AS cobertura_min,
    CASE WHEN c.prepago_ip > 0 THEN c.recursos_ampliados / c.prepago_ip END         AS cobertura_max,
    CASE WHEN c.prepago_ip > 0 THEN c.recursos_ampliados < 0.95 * c.prepago_ip END  AS alerta_cobertura
FROM j
LEFT JOIN fct_cobertura_ip c ON c.anomes = j.anomes AND c.cnpj = j.cnpj
WHERE j.ativo_total IS NOT NULL
ORDER BY j.anomes, j.ativo_total DESC;
