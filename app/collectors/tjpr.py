import json
from app.database import BASE_DIR


def coletar(processo):
    """Lê a fonte fictícia do PR, com uma estrutura diferente da de SC."""
    arquivo = BASE_DIR / 'fixtures' / 'tjpr.json'
    dados = json.loads(arquivo.read_text(encoding='utf-8'))
    for item in dados['registros']:
        if (item['cnj'], item['instancia']) == (processo['numero_cnj'], processo['instancia']):
            return item
    raise ValueError('Processo não encontrado na fonte de demonstração.')
