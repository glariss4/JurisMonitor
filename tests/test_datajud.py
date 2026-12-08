"""Verificações locais: as respostas da API são simuladas nestes testes."""
from copy import deepcopy
import pytest
from app import database, worker, tratamento
from app.collectors import datajud


@pytest.fixture
def banco(tmp_path, monkeypatch):
    monkeypatch.setattr(database, 'DB_PATH', tmp_path / 'teste.db')
    database.criar_tabelas()
    with database.conectar() as con:
        con.execute("INSERT INTO processos(numero_cnj,tribunal,instancia) VALUES ('00000013420268240000','TJSC',1)")
    with database.conectar() as con:
        return dict(con.execute('SELECT * FROM processos').fetchone())


def resposta():
    return {'hits': {'total': {'value': 1, 'relation': 'eq'}, 'hits': [{'_source': {
        'numeroProcesso': '00000013420268240000', 'tribunal': 'TJSC', 'grau': 'G1', 'nivelSigilo': 0,
        'classe': {'nome': 'Classe fictícia'}, 'orgaoJulgador': {'nome': 'Vara fictícia'},
        'movimentos': [{'codigo': 1, 'nome': 'Intimação expedida', 'dataHora': '2024-01-01T12:00:00Z'},
                       {'codigo': 1, 'nome': 'Intimação expedida', 'dataHora': '2024-01-01T13:00:00Z'}],
        'partes': ['não armazenar']
    }}]}}


def test_selecao_de_campos(banco):
    dados = datajud.extrair(resposta(), banco)
    assert 'partes' not in dados
    assert len(dados['movimentos']) == 2


@pytest.mark.parametrize('campo,valor', [('grau','G2'), ('nivelSigilo',1), ('tribunal','TJPR')])
def test_resposta_incompativel(banco, campo, valor):
    r = resposta(); r['hits']['hits'][0]['_source'][campo] = valor
    with pytest.raises(ValueError):
        datajud.extrair(r, banco)


def test_ambiguidade(banco):
    r = resposta(); r['hits']['total']['value'] = 2
    with pytest.raises(ValueError):
        datajud.extrair(r, banco)


def test_worker_datajud(banco, monkeypatch):
    monkeypatch.setattr(worker, 'MODO', 'DATAJUD')
    monkeypatch.setattr(tratamento, 'MODO', 'DATAJUD')
    monkeypatch.setattr(worker.time, 'sleep', lambda _: None)
    monkeypatch.setattr(worker, 'COLETORES', {'TJSC': lambda p: datajud.extrair(resposta(), p)})
    worker.executar_ciclo(True)
    worker.executar_ciclo(True)
    with database.conectar() as con:
        assert con.execute('SELECT count(*) FROM movimentacoes').fetchone()[0] == 2
        assert [r[0] for r in con.execute('SELECT novidades FROM execucoes ORDER BY id')] == [2,0]
        assert con.execute('SELECT origem FROM coletas').fetchone()[0] == 'DATAJUD:TJSC'
        assert con.execute('SELECT situacao FROM processos').fetchone()[0] is None


def test_demo_preservado(banco, monkeypatch):
    monkeypatch.setattr(worker, 'MODO', 'DEMO')
    monkeypatch.setattr(tratamento, 'MODO', 'DEMO')
    monkeypatch.setattr(worker, 'COLETORES', {'TJSC': worker.tjsc.coletar})
    worker.executar_ciclo(True)
    worker.executar_ciclo(True)
    with database.conectar() as con:
        assert con.execute('SELECT count(*) FROM movimentacoes').fetchone()[0] == 1
        assert [r[0] for r in con.execute('SELECT novidades FROM execucoes ORDER BY id')] == [1,0]


def test_consulta_http(banco, monkeypatch):
    monkeypatch.setenv('DATAJUD_API_KEY', 'chave-de-teste')
    def post(url, **kwargs):
        assert url == datajud.ENDPOINTS['TJSC']
        assert kwargs['headers']['Authorization'] == 'APIKey chave-de-teste'
        assert kwargs['timeout'] == 20
        return datajud.httpx.Response(200, json=resposta())
    monkeypatch.setattr(datajud.httpx, 'post', post)
    assert datajud.coletar(banco)['grau'] == 'G1'


def test_falha_http(banco, monkeypatch):
    monkeypatch.setenv('DATAJUD_API_KEY', 'chave-de-teste')
    monkeypatch.setattr(datajud.httpx, 'post', lambda *a, **kw: datajud.httpx.Response(429))
    with pytest.raises(ValueError, match='429'):
        datajud.coletar(banco)
