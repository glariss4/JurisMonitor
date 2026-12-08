import json
from app.database import BASE_DIR


def coletar(processo):
    """Lê a fonte fictícia de SC. Não acessa o EPROC real."""
    arquivo = BASE_DIR / 'fixtures' / 'tjsc.json'
    dados = json.loads(arquivo.read_text(encoding='utf-8'))
    for item in dados['processos']:
        if (item['numero'], item['grau']) == (processo['numero_cnj'], processo['instancia']):
            return item
    raise ValueError('Processo não encontrado na fonte de demonstração.')
