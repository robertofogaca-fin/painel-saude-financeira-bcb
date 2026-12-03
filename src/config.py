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

# Primeira data-base da série. A extração baixa tudo o que foi publicado desde então,
# então cada novo trimestre entra na série sem tirar o mais antigo.
DATA_INICIAL = 202309

# Unidade de análise: conglomerado prudencial (TipoInstituicao = 1).
# Motivo: o Índice de Basileia só existe nessa visão. Para evitar distorção,
# o universo do painel será apenas o conglomerado prudencial LIDERADO por uma IP
# (regra aplicada na Fase 3, em SQL):
#   SegmentoTb = 'Instituição de Pagamento'
#   AND Situacao = 'A'
#   AND CodInst = CnpjInstituicaoLider do seu CodConglomeradoPrudencial
TIPO_INSTITUICAO = 1

# Relatórios do IF.data usados no MVP (NumeroRelatorio -> apelido)
RELATORIOS = {
    "1": "resumo",
    "4": "dre",
    "5": "capital",
}

# Rede: a API do IF.data costuma devolver erro 500 por alguns minutos
TIMEOUT_S = 120
TENTATIVAS = 5
ESPERA_BASE_S = 30   # espera de 30s, 60s, 90s e 120s entre as tentativas (até ~5 min)

# Checagem da data-base mais recente (antes de publicar no app).
# Se o BCB publicou o cadastro, mas ainda não todos os balanços, a data nova
# aparece "encolhida". Nesse caso a carga para e o app continua na data anterior.
MIN_COBERTURA_ULTIMA_DATA = 0.90   # mínimo de conglomerados em relação à data anterior
