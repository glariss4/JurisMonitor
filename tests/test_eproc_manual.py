"""Testes de importação com amostras fictícias, sem conexão ao tribunal."""
from copy import deepcopy
import pytest
from app import database, importar_eproc, tratamento, reprocessamento, worker, consultas


@pytest.fixture
def amostra(tmp_path, monkeypatch):
    monkeypatch.setattr(database, 'DB_PATH', tmp_path / 'eproc.db')
    for modulo in (importar_eproc, tratamento, reprocessamento, worker, consultas):
        monkeypatch.setattr(modulo, 'MODO', 'EPROC_MANUAL')
    return {'numero': '0000001-34.2026.8.24.0000', 'tribunal': 'TJSC', 'instancia': 1,
            'classe': 'Classe fictícia', 'vara': 'Vara fictícia', 'situacao': 'MOVIMENTO',
            'movimentos': [{'evento': '1', 'data': '01/01/2026 12:00:00', 'descricao': 'PETIÇÃO'}]}


def test_importa_e_reprocessa(amostra):
    assert importar_eproc.importar(amostra) == 1
    assert importar_eproc.importar(amostra) == 0
    with database.conectar() as con:
        assert con.execute('SELECT count(*) FROM movimentacoes').fetchone()[0] == 1
        assert con.execute('SELECT origem FROM coletas').fetchone()[0] == 'EPROC_MANUAL:TJSC'
        p = con.execute('SELECT * FROM processos').fetchone()
        assert p['classe'] == 'Classe fictícia'
        assert consultas.status_atualizacao(p, None) == 'Importado manualmente'
    assert reprocessamento.reconstruir(1) == ('SUCESSO', 2, 1, 3)


def test_rejeita_amostra_invalida(amostra):
    importar_eproc.importar(amostra)
    invalida = deepcopy(amostra)
    invalida['movimentos'][0]['data'] = '31/02/2026 12:00:00'
    with pytest.raises(ValueError):
        importar_eproc.importar(invalida)
    with database.conectar() as con:
        assert con.execute('SELECT count(*) FROM movimentacoes').fetchone()[0] == 1


def test_rejeita_campos_extras(amostra):
    amostra['partes'] = ['não armazenar']
    with pytest.raises(ValueError):
        importar_eproc.importar(amostra)


def test_worker_nao_consulta(amostra):
    with pytest.raises(ValueError, match='não realiza'):
        worker.executar_ciclo(True)
