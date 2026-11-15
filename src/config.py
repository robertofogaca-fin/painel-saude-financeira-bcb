"""Configurações do projeto Painel de Saúde Financeira de IPs (IF.data / BCB)."""
from pathlib import Path

# Pastas
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
WAREHOUSE = ROOT / "data" / "warehouse.duckdb"
APP_DATA = ROOT / "data" / "app"  # Parquet pequenos que o app lê (vão para o GitHub)

# Quantos trimestres publicados baixar (12 = 3 anos)
N_TRIMESTRES = 12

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

# Rede
TIMEOUT_S = 120
TENTATIVAS = 3
