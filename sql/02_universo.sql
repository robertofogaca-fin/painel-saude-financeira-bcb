-- =====================================================================
-- 02 · UNIVERSO: conglomerados prudenciais LIDERADOS por uma IP
--   regra: IP autorizada (SegmentoTb), ativa, e o CNPJ dela é o CNPJ líder
--   do seu próprio conglomerado prudencial. IPs dentro de grupos bancários
--   (ex.: Getnet/Santander, Redecard/Itaú) ficam de fora para não distorcer.
--
--   A regra usa só a linha da própria IP (CnpjInstituicaoLider vem nela).
--   A linha do conglomerado (Td = 'C') só traz o nome e o segmento. Desde dez/2026
--   a API do IF.data deixou de devolver essas linhas, então o nome vem, nesta ordem:
--   do cadastro da mesma data-base, da tabela de referência versionada em data/ref/
--   e, por último, da própria IP.
-- =====================================================================
CREATE OR REPLACE TABLE ref_conglomerado AS
SELECT * FROM read_csv('{ref}', header = true, all_varchar = true);

CREATE OR REPLACE TABLE dim_conglomerado_ip AS
SELECT
    ip.anomes,
    ip.cod_conglomerado_prudencial                              AS cod_conglomerado,
    coalesce(cp.nome_instituicao, ref.nome_conglomerado,
             ip.nome_instituicao || ' - PRUDENCIAL')            AS nome_conglomerado,
    ip.cod_inst                                                 AS cnpj_ip_lider,
    ip.nome_instituicao                                         AS nome_ip_lider,
    -- S1 a S5. A linha da IP traz o mesmo segmento do conglomerado (conferido nos
    -- 12 trimestres de 09/2023 a 06/2026)
    coalesce(cp.segmento_prudencial, ip.segmento_prudencial)    AS segmento_prudencial,
    coalesce(cp.tcb, ref.tcb, ip.tcb)                           AS tcb_conglomerado,
    ip.uf,
    ip.municipio
FROM stg_cadastro ip
LEFT JOIN stg_cadastro cp
  ON cp.anomes   = ip.anomes
 AND cp.cod_inst = ip.cod_conglomerado_prudencial
LEFT JOIN ref_conglomerado ref
  ON ref.cod_conglomerado = ip.cod_conglomerado_prudencial
WHERE ip.segmento_tb = 'Instituição de Pagamento'
  AND ip.situacao    = 'A'
  AND ip.cod_conglomerado_prudencial IS NOT NULL
  AND ip.cod_inst    = ip.cnpj_lider;

-- =====================================================================
-- Todo o sistema: um conglomerado prudencial (ou instituição independente) por linha,
-- agrupado pelo tipo da instituição LÍDER. Códigos do tipo de instituição do IF.data
-- (filtro "TI"): 1 BB, 2 banco comercial, 4 BNDES, 5 banco de desenvolvimento, 6/7 caixas
-- econômicas, 8 banco múltiplo, 11 banco múltiplo cooperativo, 13 banco de investimento,
-- 28 filial de banco estrangeiro, 39 banco de câmbio, 14 financeira (SCFI), 15/16/21
-- corretoras e distribuidoras, 41 IP, 43 SCD, 44 SEP. As cooperativas vêm sem líder
-- informado e são identificadas pelo tipo do conglomerado (TCB b3S/b3C).
-- Os conglomerados do universo das IPs (dim_conglomerado_ip) ficam sempre no grupo das IPs.
-- =====================================================================
-- Grupo a partir do tipo da instituição (código "TI" do IF.data) e do tipo de consolidado
-- (TCB). Usado para o líder do conglomerado e para a instituição individual
CREATE OR REPLACE MACRO grupo_do_tipo(tipo, tcb) AS
    CASE
        WHEN tipo = '41'                                                THEN 'Instituições de pagamento'
        WHEN tipo IN ('1', '2', '3', '4', '5', '6', '7', '8', '11', '13', '28', '39') THEN 'Bancos'
        WHEN lower(tcb) LIKE 'b3%' OR tipo = '9'                         THEN 'Cooperativas'
        WHEN tipo IN ('43', '44')                                       THEN 'SCDs e SEPs'
        WHEN tipo = '14'                                                THEN 'Financeiras'
        WHEN tipo IN ('15', '16', '21')                                 THEN 'Corretoras e distribuidoras'
        ELSE 'Outras'
    END;

CREATE OR REPLACE TABLE dim_conglomerado AS
WITH congl AS (
    SELECT
        c.anomes,
        c.cod_inst                                                  AS cod_conglomerado,
        coalesce(ip.nome_conglomerado, c.nome_instituicao)          AS nome_conglomerado,
        c.tcb,
        coalesce(c.segmento_prudencial, ip.segmento_prudencial)     AS segmento_prudencial,
        c.segmento_lider,
        coalesce(c.uf, ip.uf)                                       AS uf,
        ip.cod_conglomerado IS NOT NULL                             AS universo_ip,
        ip.nome_ip_lider,
        ip.cnpj_ip_lider
    FROM stg_cadastro c
    LEFT JOIN dim_conglomerado_ip ip
      ON ip.anomes = c.anomes AND ip.cod_conglomerado = c.cod_inst
    WHERE c.segmento_tb IS NULL                       -- linha do conglomerado/independente
      AND c.cod_inst = c.cod_conglomerado_prudencial
      AND coalesce(c.situacao, 'A') = 'A'
    UNION ALL
    -- conglomerados de IP sem a linha própria no cadastro (cadastro antigo da API)
    SELECT anomes, cod_conglomerado, nome_conglomerado, tcb_conglomerado, segmento_prudencial,
           '41', uf, true, nome_ip_lider, cnpj_ip_lider
    FROM dim_conglomerado_ip ip
    WHERE NOT EXISTS (SELECT 1 FROM stg_cadastro c
                      WHERE c.anomes = ip.anomes AND c.cod_inst = ip.cod_conglomerado
                        AND c.segmento_tb IS NULL)
)
SELECT
    *,
    CASE WHEN universo_ip THEN 'Instituições de pagamento'
         ELSE grupo_do_tipo(segmento_lider, tcb) END AS grupo
FROM congl;
