"""Testes do relatório trimestral em PDF, com os dados publicados em data/app/."""
import sys
from pathlib import Path

import pytest

pytest.importorskip("reportlab")
pytest.importorskip("matplotlib")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import gerar_relatorio as rel  # noqa: E402


def test_gera_pdf_da_data_base_mais_recente(tmp_path):
    arq = rel.gerar(saida=tmp_path)
    assert arq.exists() and arq.read_bytes()[:4] == b"%PDF"
    assert arq.stat().st_size > 20_000


def test_destaques_em_markdown():
    md = rel.resumo_markdown()
    linhas = md.splitlines()
    assert len(linhas) >= 4
    assert all(linha.startswith("- ") for linha in linhas)
    assert "**" in md and "<b>" not in md


def test_data_base_inexistente_avisa():
    with pytest.raises(SystemExit):
        rel.gerar(190001)
