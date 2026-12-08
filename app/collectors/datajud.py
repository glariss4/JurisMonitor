"""JM02: consulta alternativa à API pública do CNJ (não ao EPROC)."""
import os
from datetime import datetime, timezone

import httpx

ENDPOINTS = {
    'TJSC': 'https://api-publica.datajud.cnj.jus.br/api_publica_tjsc/_search',
    'TJPR': 'https://api-publica.datajud.cnj.jus.br/api_publica_tjpr/_search',
}


def converter_data(valor):
    # Mantém a hora do evento para distinguir movimentos do mesmo dia.
    data = datetime.fromisoformat(valor.replace('Z', '+00:00'))
    if data.tzinfo is None:
        raise ValueError('DataJud retornou data sem fuso horário.')
    return data.astimezone(timezone.utc).isoformat(timespec='microseconds')


def extrair(resposta, processo):
    """Confere a identidade e guarda apenas os campos necessários."""
    if resposta.get('timed_out') or resposta.get('_shards', {}).get('failed', 0):
        raise ValueError('DataJud retornou uma pesquisa incompleta.')
    bloco = resposta['hits']
    total = bloco['total']
    quantidade = total['value'] if isinstance(total, dict) else total
    if quantidade == 0:
        raise ValueError('Processo não localizado no DataJud neste grau.')
    # Não escolhe arbitrariamente entre registros do mesmo processo.
    if quantidade != 1 or len(bloco['hits']) != 1 or (isinstance(total, dict) and total.get('relation') != 'eq'):
        raise ValueError('DataJud retornou registros ambíguos para o processo.')
    item = bloco['hits'][0]['_source']
    if (item['numeroProcesso'], item['tribunal'], item['grau']) != (
        processo['numero_cnj'], processo['tribunal'], f"G{processo['instancia']}"
    ):
        raise ValueError('Identificação do processo divergente.')
    if item.get('nivelSigilo') != 0:
        raise ValueError('Registro sem confirmação de acesso público.')
    movimentos = item['movimentos']
    if not isinstance(movimentos, list):
        raise ValueError('Formato das movimentações inválido.')
    # Não guarda partes, documentos ou complementos dos movimentos.
    return {
        'numeroProcesso': item['numeroProcesso'], 'tribunal': item['tribunal'],
        'grau': item['grau'], 'nivelSigilo': item['nivelSigilo'],
        'sistema': {'nome': (item.get('sistema') or {}).get('nome')},
        'classe': {'nome': (item.get('classe') or {}).get('nome')},
        'orgaoJulgador': {'nome': (item.get('orgaoJulgador') or {}).get('nome')},
        'dataHoraUltimaAtualizacao': item.get('dataHoraUltimaAtualizacao'),
        'movimentos': [{'codigo': m['codigo'], 'nome': m['nome'],
                        'dataHora': m['dataHora']} for m in movimentos],
    }


def coletar(processo):
    chave = os.getenv('DATAJUD_API_KEY', '').strip()
    if not chave:
        raise ValueError('Chave pública DATAJUD_API_KEY não configurada.')
    # Consulta somente o número e a instância cadastrados pelo usuário.
    consulta = {
        'size': 2, 'track_total_hits': True,
        'query': {'bool': {'filter': [
            {'match': {'numeroProcesso': processo['numero_cnj']}},
            {'match': {'grau': f"G{processo['instancia']}"}},
            {'term': {'nivelSigilo': 0}},
        ]}},
        '_source': ['numeroProcesso', 'tribunal', 'grau', 'nivelSigilo',
                    'sistema.nome', 'classe.nome', 'orgaoJulgador.nome',
                    'dataHoraUltimaAtualizacao', 'movimentos.codigo',
                    'movimentos.nome', 'movimentos.dataHora'],
    }
    try:
        resposta = httpx.post(ENDPOINTS[processo['tribunal']], json=consulta,
                             headers={'Authorization': f'APIKey {chave}'},
                             timeout=20, follow_redirects=False)
    except httpx.RequestError as erro:
        raise ValueError('Falha de comunicação com o DataJud.') from erro
    # Não tenta contornar limites de acesso nem erros de autenticação.
    if resposta.status_code != 200:
        raise ValueError(f'DataJud retornou HTTP {resposta.status_code}.')
    return extrair(resposta.json(), processo)
