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
