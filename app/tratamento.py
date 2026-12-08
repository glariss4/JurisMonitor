import hashlib
import json
from datetime import date, datetime, timezone

from app.database import conectar, MODO
from app.collectors.datajud import converter_data
from app.collectors.eproc_manual import normalizar_eproc


def normalizar(resposta, processo):
    """Converte os formatos de origem para um padrão único."""
    if MODO == 'DATAJUD':
        return normalizar_datajud(resposta, processo)
    if MODO == 'EPROC_MANUAL':
        return normalizar_eproc(resposta, processo)
    if processo['tribunal'] == 'TJSC':
        numero, grau = resposta['numero'], resposta['grau']
        campos = {'classe': 'classe', 'vara': 'vara', 'situacao': 'situacao'}
        eventos = resposta['eventos']
        chaves = ('id', 'data', 'texto')
    else:
        numero, grau = resposta['cnj'], resposta['instancia']
        campos = {'classe': 'tipo', 'vara': 'unidade', 'situacao': 'status'}
        eventos = resposta['movimentos']
        chaves = ('codigo', 'quando', 'descricao')

    # A resposta deve pertencer ao processo solicitado.
    if (numero, grau) != (processo['numero_cnj'], processo['instancia']):
        raise ValueError('Identificação do processo divergente.')
    if not isinstance(eventos, list):
        raise ValueError('Formato das movimentações inválido.')

    dados = {}
    for destino, origem in campos.items():
        valor = resposta.get(origem)
        if valor is not None:
            if not isinstance(valor, str) or not valor.strip():
                raise ValueError('Informação processual inválida.')
            dados[destino] = valor.strip()

    movimentos = []
    for evento in eventos:
        codigo = evento.get(chaves[0])
        data_evento = evento.get(chaves[1])
        descricao = ' '.join(evento[chaves[2]].split())
        if not descricao:
            raise ValueError('Movimentação sem descrição.')
        if data_evento is not None:
            # SC usa ano-mês-dia; PR usa dia/mês/ano.
            formato = '%Y-%m-%d' if processo['tribunal'] == 'TJSC' else '%d/%m/%Y'
            data_evento = datetime.strptime(data_evento, formato).date().isoformat()
            if date.fromisoformat(data_evento) > date.today():
                raise ValueError('Data de movimentação futura.')

        # Usa o código da origem ou uma chave calculada pelos dados do evento.
        chave = f'id:{codigo}' if codigo else 'hash:' + hashlib.sha256(
            json.dumps([data_evento, descricao.casefold()], ensure_ascii=False).encode()
        ).hexdigest()
        movimentos.append((chave, data_evento, descricao))
    return dados, movimentos



def normalizar_datajud(resposta, processo):
    # O DataJud não fornece uma situação processual única neste formato.
    # Não inventa uma situação nem substitui campos por valores ausentes.
    if (resposta['numeroProcesso'], resposta['tribunal'], resposta['grau']) != (
        processo['numero_cnj'], processo['tribunal'], f"G{processo['instancia']}"
    ) or resposta.get('nivelSigilo') != 0:
        raise ValueError('Identificação ou sigilo incompatível.')
    dados = {}
    for campo, origem in [('classe', 'classe'), ('vara', 'orgaoJulgador')]:
        valor = resposta[origem].get('nome')
        if valor is not None:
            if not isinstance(valor, str) or not valor.strip():
                raise ValueError('Informação processual inválida.')
            dados[campo] = valor.strip()
    movimentos = []
    for evento in resposta['movimentos']:
        descricao = ' '.join(evento['nome'].split())
        data_evento = converter_data(evento['dataHora'])
        if not descricao or datetime.fromisoformat(data_evento) > datetime.now(timezone.utc):
            raise ValueError('Movimentação inválida.')
        # O código TPU identifica o tipo, não uma ocorrência individual.
        # Combina tipo, horário e descrição para evitar duplicar eventos.
        chave = 'datajud:' + hashlib.sha256(json.dumps(
            [evento['codigo'], data_evento, descricao.casefold()],
            ensure_ascii=False).encode()).hexdigest()
        movimentos.append((chave, data_evento, descricao))
    return dados, movimentos

def classificar_movimentacao(descricao):
    # Identifica movimentações que merecem atenção das áreas.
    # A relevância não determina a existência de um prazo aberto.
    texto = descricao.casefold()

    termos = (
        'intimação',
        'decisão',
        'sentença',
        'acordo homologado',
        'homologação de acordo',
        'homologada a transação',
        'decorrido prazo',
        'penhora',
        'bloqueio judicial'
    )

    return 'ALTA' if any(termo in texto for termo in termos) else 'NORMAL'


def processar_coleta(processo, coleta_id, resposta, agora):
    """Salva somente novidades e preserva os dados anteriores em caso de erro."""
    dados, movimentos = normalizar(resposta, processo)
    novidades = 0
    with conectar() as conexao:
        atual = conexao.execute('SELECT * FROM processos WHERE id = ?', (processo['id'],)).fetchone()
        if atual is None:
            raise ValueError('Processo não encontrado.')

        # Campos ausentes na resposta não apagam informações já conhecidas.
        for campo, valor in dados.items():
            if atual[campo] != valor:
                conexao.execute('''INSERT INTO historico_alteracoes
                    (processo_id, coleta_id, campo, valor_anterior, valor_novo, identificado_em)
                    VALUES (?, ?, ?, ?, ?, ?)''',
                    (processo['id'], coleta_id, campo, atual[campo], valor, agora))
                # O nome da coluna vem do mapeamento fixo da função normalizar.
                conexao.execute(f'UPDATE processos SET {campo} = ? WHERE id = ?', (valor, processo['id']))

        for chave, data_evento, descricao in movimentos:
            existente = conexao.execute('''SELECT data_evento, descricao FROM movimentacoes
                WHERE processo_id = ? AND chave_evento = ?''', (processo['id'], chave)).fetchone()
            if existente:
                if (existente['data_evento'], existente['descricao']) != (data_evento, descricao):
                    raise ValueError('Movimentação com a mesma chave e conteúdo diferente.')
                continue
            conexao.execute('''INSERT INTO movimentacoes
                (processo_id, coleta_id, chave_evento, data_evento, descricao, relevancia, identificado_em)
                VALUES (?, ?, ?, ?, ?, ?, ?)''',
                (processo['id'], coleta_id, chave, data_evento, descricao,
                 classificar_movimentacao(descricao), agora))
            novidades += 1

        # A consulta só é considerada válida após todas as gravações.
        conexao.execute('UPDATE processos SET ultima_consulta_sucesso = ? WHERE id = ?',
                        (agora, processo['id']))
        conexao.execute("UPDATE coletas SET resultado = 'SUCESSO' WHERE id = ?", (coleta_id,))
    return novidades
