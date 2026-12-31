"""Configurações do projeto Painel de Saúde Financeira de IPs (IF.data / BCB)."""
from pathlib import Path

# Pastas
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
WAREHOUSE = ROOT / "data" / "warehouse.duckdb"
APP_DATA = ROOT / "data" / "app"  # Parquet pequenos que o app lê (vão para o GitHub)
# Nome e segmento dos conglomerados prudenciais (versionado). Usado quando a API não
# devolve as linhas de conglomerado do cadastro (Td = 'C').
REF_CONGLOMERADOS = ROOT / "data" / "ref" / "conglomerados_prudenciais.csv"
# Datas-base anteriores ao catálogo do site (09/2023 a 12/2024), baixadas da API Olinda
# quando ela funcionava. Versionadas, filtradas ao universo de IPs (ver data/historico/LEIA-ME.md).
HISTORICO = ROOT / "data" / "historico"

# Primeira data-base da série. A extração baixa tudo o que foi publicado desde então,
# então cada novo trimestre entra na série sem tirar o mais antigo.
DATA_INICIAL = 202309

# Fonte: os arquivos JSON que a própria página do IF.data usa
# (www3.bcb.gov.br/ifdata). A API Olinda (OData) devolve erro 500 desde nov/2026.
SITE_IFDATA = "https://www3.bcb.gov.br/ifdata/rest/"
# Catálogos de datas-base do site (um por período). O de 2000 a 2024 traz 09/2023 a 12/2024
# para todo o sistema, no mesmo formato; data/historico/ só é usado se ele faltar.
CATALOGOS = ["relatorios2025a2030", "relatorios2000a2024"]

# Unidade de análise: conglomerado prudencial. No site, é o tipo 1009
# ("Conglomerados Prudenciais e Instituições Independentes"). O universo do painel
# são os conglomerados LIDERADOS por uma IP (regra em sql/02_universo.sql).
TIPO_SITE = 1009
TIPO_SITE_INDIVIDUAL = 1006   # instituições individuais: de onde vem a IP líder de cada conglomerado
SEGMENTO_IP_SITE = "41"   # código do segmento "Instituição de Pagamento" no cadastro do site

# Relatórios usados (apelido -> nome do relatório no site)
RELATORIOS = {
    "resumo": "Resumo",
    "dre": "Demonstração de Resultado",
    "capital": "Informações de Capital",
    "ativo": "Ativo",
    "passivo": "Passivo",
}

# Balancetes COSIF (documento 4010, individual), para a cobertura do saldo de contas
# pré-pagas. Vêm do arquivo "Sociedades" da página Balancetes e Balanços Patrimoniais
# do BCB, que traz o balancete de cada IP. A lista de arquivos sai da API do site do BCB.
SITE_BCB = "https://www.bcb.gov.br"
LISTA_BALANCETES = ("/api/servico/sitebcb/Documentos/byListGuid?tronco=estabilidadefinanceira"
                    "&guidLista=a11917e4-c729-4259-bd4e-0266827b6acd"
                    "&ordem=DataDocumento%20desc&pasta=/Sociedades")
# Primeira data-base com cobertura: até 12/2024 o arquivo vem no COSIF antigo (códigos de
# 8 dígitos, contas só até o nível 3), sem a CCME e os títulos vinculados separados.
INICIO_COBERTURA = 202503
# Contas usadas (código COSIF de 10 dígitos -> apelido). Ver a decisão 10 do README.
CONTAS_COSIF = {
    "4193000009": "prepago",          # 4.1.9.30.00-9 Conta de pagamento pré-paga (passivo)
    "3096600002": "prepago_str",      # 3.0.9.66.00-2 Conta pré-paga no fechamento do STR (controle)
    "1420200001": "ccme",             # 1.4.2.02.00-1 BCB - depósitos de moeda eletrônica
    "1362500003": "titulos_vinculados",  # 1.3.6.25.00-3 Títulos vinculados a saldos em conta pré-paga
    "1420600003": "conta_pi",         # 1.4.2.06.00-3 BCB - conta de pagamento instantâneo (só informativa: não entra na cobertura)
    "1211000001": "compromissadas",   # 1.2.1.10.00-1 Revendas a liquidar - posição bancada
}

# Rede: os servidores do BCB costumam ficar fora do ar por alguns minutos
TIMEOUT_S = 180
TENTATIVAS = 5
ESPERA_BASE_S = 30   # espera de 30s, 60s, 90s e 120s entre as tentativas (até ~5 min)

# Checagem da data-base mais recente (antes de publicar no app).
# Se o BCB publicou o cadastro, mas ainda não todos os balanços, a data nova
# aparece "encolhida". Nesse caso a carga para e o app continua na data anterior.
MIN_COBERTURA_ULTIMA_DATA = 0.90   # mínimo de conglomerados em relação à data anterior
