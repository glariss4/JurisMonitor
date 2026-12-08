"""Testes locais de reconstrução; nenhuma consulta externa é realizada."""
import json
from copy import deepcopy

import pytest
from app import database, worker, tratamento, reprocessamento


@pytest.fixture
def banco(tmp_path, monkeypatch):
    monkeypatch.setattr(database, 'DB_PATH', tmp_path / 'teste.db')
    for modulo in (worker, tratamento, reprocessamento):
        monkeypatch.setattr(modulo, 'MODO', 'DEMO')
    monkeypatch.setattr(worker, 'COLETORES', {'TJSC': worker.tjsc.coletar})
    database.criar_tabelas()
    reprocessamento.criar_auditoria()
    with database.conectar() as con:
        con.execute("INSERT INTO processos(numero_cnj,tribunal,instancia) VALUES ('00000013420268240000','TJSC',1)")
    return 1


def test_reconstroi_sem_duplicar(banco, monkeypatch):
    worker.executar_ciclo(True)
    with database.conectar() as con:
        primeira = con.execute('SELECT * FROM processos').fetchone()
        resposta = json.loads(con.execute('SELECT dados_origem FROM coletas').fetchone()[0])
    nova = deepcopy(resposta)
    nova['vara'] = '2ª Vara Cível (fictícia)'
    nova['eventos'].append({'id': 'SC-X', 'data': '2024-01-01', 'texto': 'Sentença'})
    monkeypatch.setattr(worker, 'COLETORES', {'TJSC': lambda p: nova})
    worker.executar_ciclo(True)
    worker.executar_ciclo(True)
    with database.conectar() as con:
        antes = dict(con.execute('SELECT * FROM processos').fetchone())
        originais = [tuple(r) for r in con.execute('SELECT * FROM coletas ORDER BY id')]
        con.execute("UPDATE movimentacoes SET relevancia = 'NORMAL'")
        con.execute("UPDATE processos SET vara = 'Dado incorreto'")
    # A prévia não grava as correções.
    assert reprocessamento.reconstruir(banco) == ('SUCESSO', 3, 2, 4)
    with database.conectar() as con:
        assert con.execute('SELECT vara FROM processos').fetchone()[0] == 'Dado incorreto'
    for _ in range(2):
        assert reprocessamento.reconstruir(banco, True) == ('SUCESSO', 3, 2, 4)
    with database.conectar() as con:
        assert dict(con.execute('SELECT * FROM processos').fetchone()) == antes
        assert [tuple(r) for r in con.execute('SELECT * FROM coletas ORDER BY id')] == originais
        assert con.execute('SELECT COUNT(*) FROM movimentacoes').fetchone()[0] == 2
        assert con.execute('SELECT COUNT(*) FROM historico_alteracoes').fetchone()[0] == 4
        assert con.execute("SELECT relevancia FROM movimentacoes WHERE descricao = 'Sentença'").fetchone()[0] == 'ALTA'
        assert con.execute('SELECT COUNT(*) FROM reprocessamentos').fetchone()[0] == 2


def test_preserva_dados_se_resposta_invalida(banco):
    worker.executar_ciclo(True)
    with database.conectar() as con:
        con.execute("UPDATE coletas SET dados_origem = '{}' WHERE id = 1")
        antes = [tuple(r) for r in con.execute('SELECT * FROM movimentacoes')]
    with pytest.raises(ValueError, match='Coleta 1'):
        reprocessamento.reconstruir(banco, True)
    with database.conectar() as con:
        assert [tuple(r) for r in con.execute('SELECT * FROM movimentacoes')] == antes


def test_sem_coleta(banco):
    assert reprocessamento.reconstruir(banco, True) == ('SEM_DADOS', 0, 0, 0)


def test_falha_sem_resposta_nao_apaga_historico(banco, monkeypatch):
    worker.executar_ciclo(True)
    def falhar(p):
        raise ValueError('Fonte indisponível')
    monkeypatch.setattr(worker, 'COLETORES', {'TJSC': falhar})
    worker.executar_ciclo(True)
    assert reprocessamento.reconstruir(banco, True) == ('SUCESSO', 1, 1, 3)
    with database.conectar() as con:
        assert con.execute("SELECT COUNT(*) FROM coletas WHERE resultado = 'ERRO'").fetchone()[0] == 1
        assert con.execute('SELECT COUNT(*) FROM movimentacoes').fetchone()[0] == 1
