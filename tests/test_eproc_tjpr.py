"""Testa o segundo tribunal com informações fictícias, sem acessar o EPROC."""
from copy import deepcopy
import pytest
from app import database, importar_eproc, tratamento, reprocessamento


@pytest.fixture
def amostras(tmp_path, monkeypatch):
    monkeypatch.setattr(database, 'DB_PATH', tmp_path / 'eproc.db')
    for modulo in (importar_eproc, tratamento, reprocessamento):
        monkeypatch.setattr(modulo, 'MODO', 'EPROC_MANUAL')
    sc = {'numero': '0000001-34.2026.8.24.0000', 'tribunal': 'TJSC', 'instancia': 1,
          'classe': 'Classe fictícia', 'vara': 'Vara fictícia', 'situacao': 'MOVIMENTO',
          'movimentos': [{'evento': '1', 'data': '01/01/2026 12:00:00', 'descricao': 'PETIÇÃO'}]}
    pr = deepcopy(sc)
    pr.update(numero='0000001-56.2026.8.16.0000', tribunal='TJPR')
    return sc, pr


def test_duas_fontes_e_duplicidade(amostras):
    sc, pr = amostras
    assert importar_eproc.importar(sc) == 1
    assert importar_eproc.importar(pr) == 1
    assert importar_eproc.importar(pr) == 0
    with database.conectar() as con:
        assert con.execute('SELECT COUNT(*) FROM movimentacoes').fetchone()[0] == 2
        assert [r[0] for r in con.execute('SELECT origem FROM coletas ORDER BY id')] == ['EPROC_MANUAL:TJSC', 'EPROC_MANUAL:TJPR', 'EPROC_MANUAL:TJPR']
        assert [r[0] for r in con.execute('SELECT tribunal FROM execucoes ORDER BY id')] == ['TJSC', 'TJPR', 'TJPR']
    assert reprocessamento.reconstruir(2) == ('SUCESSO', 2, 1, 3)


def test_tribunal_divergente(amostras):
    sc, pr = amostras
    importar_eproc.importar(sc)
    pr['tribunal'] = 'TJSC'
    with pytest.raises(ValueError):
        importar_eproc.importar(pr)
    with database.conectar() as con:
        assert con.execute('SELECT COUNT(*) FROM processos').fetchone()[0] == 1


def test_segunda_instancia_nao_suportada(amostras):
    _, pr = amostras
    pr['instancia'] = 2
    with pytest.raises(ValueError):
        importar_eproc.importar(pr)
