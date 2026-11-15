-- =====================================================================
-- 02 · UNIVERSO: conglomerados prudenciais LIDERADOS por uma IP
--   regra: IP autorizada (SegmentoTb), ativa, e o CNPJ dela é o CNPJ líder
--   do seu próprio conglomerado prudencial. IPs dentro de grupos bancários
--   (ex.: Getnet/Santander, Redecard/Itaú) ficam de fora para não distorcer.
-- =====================================================================
CREATE OR REPLACE TABLE dim_conglomerado_ip AS
SELECT
    ip.anomes,
    ip.cod_conglomerado_prudencial          AS cod_conglomerado,
    cp.nome_instituicao                     AS nome_conglomerado,
    ip.cod_inst                             AS cnpj_ip_lider,
    ip.nome_instituicao                     AS nome_ip_lider,
    cp.segmento_prudencial,                 -- S1 a S5
    cp.tcb                                  AS tcb_conglomerado,
    ip.uf,
    ip.municipio
FROM stg_cadastro ip
JOIN stg_cadastro cp
  ON cp.anomes  = ip.anomes
 AND cp.cod_inst = ip.cod_conglomerado_prudencial
WHERE ip.segmento_tb = 'Instituição de Pagamento'
  AND ip.situacao    = 'A'
  AND ip.cod_inst    = cp.cnpj_lider;
