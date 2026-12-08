"""Valida os campos selecionados de uma consulta pública feita manualmente."""
import re
from datetime import datetime


def numero_cnj(valor, tribunal):
    if not isinstance(valor, str) or not re.fullmatch(r'(?:[0-9]{20}|[0-9]{7}-[0-9]{2}\.[0-9]{4}\.[0-9]\.[0-9]{2}\.[0-9]{4})', valor):
        raise ValueError('Número CNJ inválido.')
    n = re.sub(r'\D', '', valor)
    # Confere o segmento de Justiça Estadual e o tribunal declarado.
    codigos = {'TJSC': '824', 'TJPR': '816'}
    if not isinstance(tribunal, str) or tribunal not in codigos or n[13:16] != codigos[tribunal] or int(n[:7] + n[9:] + n[7:9]) % 97 != 1:
        raise ValueError('Número CNJ inválido ou incompatível com o tribunal.')
    return n


def texto(valor):
    if not isinstance(valor, str) or not valor.strip() or len(valor) > 2000:
        raise ValueError('Campo de texto inválido.')
    return ' '.join(valor.split())


def normalizar_eproc(resposta, processo):
    # Aceita amostras públicas de primeiro grau de SC e PR.
    if not isinstance(resposta, dict) or set(resposta) != {'numero', 'tribunal', 'instancia', 'classe', 'vara', 'situacao', 'movimentos'}:
        raise ValueError('Formato de importação não reconhecido.')
    n = numero_cnj(resposta['numero'], resposta['tribunal'])
    if (n, resposta['tribunal'], resposta['instancia']) != (processo['numero_cnj'], processo['tribunal'], processo['instancia']) or type(resposta['instancia']) is not int or resposta['instancia'] != 1:
        raise ValueError('Identificação do processo incompatível.')
    dados = {campo: texto(resposta[campo]) for campo in ('classe', 'vara', 'situacao')}
    if not isinstance(resposta['movimentos'], list) or not resposta['movimentos']:
        raise ValueError('Nenhuma movimentação disponível na amostra.')
    movimentos = []
    chaves = set()
    for evento in resposta['movimentos']:
        if not isinstance(evento, dict) or set(evento) != {'evento', 'data', 'descricao'}:
            raise ValueError('Formato da movimentação inválido.')
        codigo = evento['evento']
        if not isinstance(codigo, str) or not re.fullmatch(r'[1-9][0-9]*', codigo) or codigo in chaves:
            raise ValueError('Número de evento inválido ou repetido na amostra.')
        chaves.add(codigo)
        data = datetime.strptime(texto(evento['data']), '%d/%m/%Y %H:%M:%S')
        if data.date() > datetime.now().date():
            raise ValueError('Data de movimentação futura.')
        # Mantém o horário local exibido na fonte, sem supor conversão para UTC.
        movimentos.append(('eproc:' + codigo, data.isoformat(sep=' '), texto(evento['descricao'])))
    return dados, movimentos
