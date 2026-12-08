from datetime import datetime, timedelta, timezone
from typing import Literal
from fastapi import APIRouter, HTTPException
from app.database import conectar, MODO

router = APIRouter(prefix='/monitoramento')
INTERVALOS = {'ALTA': 1, 'NORMAL': 24, 'BAIXA': 168}


# A atualização depende da última consulta válida, não da data do evento.
def status_atualizacao(processo, agora):
    if MODO == 'EPROC_MANUAL' and processo['ultima_consulta_sucesso']:
        return 'Importado manualmente'
    if not processo['ativo']:
        return 'Inativo'
    if not processo['ultima_consulta_sucesso']:
        return 'Aguardando consulta'
    data = datetime.fromisoformat(processo['ultima_consulta_sucesso'])
    if data.tzinfo is None:
        data = data.replace(tzinfo=timezone.utc)
    limite = timedelta(hours=INTERVALOS[processo['prioridade']])
    return 'Desatualizado' if agora - data >= limite else 'Atualizado'


@router.get('/processos', tags=['JM04 - Consulta de Processos'])
def consultar_processos(numero: str = '', tribunal: Literal['TJSC', 'TJPR'] | None = None,
                       prioridade: Literal['ALTA', 'NORMAL', 'BAIXA'] | None = None,
                       atualizacao: Literal['Atualizado', 'Desatualizado', 'Aguardando consulta', 'Inativo'] | None = None):
    # Os filtros usam parâmetros SQL, sem concatenar valores do usuário.
    sql = '''SELECT p.*,
        (SELECT m.descricao FROM movimentacoes m WHERE m.processo_id = p.id
         ORDER BY m.data_evento DESC, m.id DESC LIMIT 1) AS ultima_movimentacao,
        (SELECT c.resultado FROM coletas c WHERE c.processo_id = p.id
         ORDER BY c.id DESC LIMIT 1) AS ultimo_resultado
        FROM processos p WHERE 1=1'''
    parametros = []
    if numero.strip():
        sql += ' AND p.numero_cnj LIKE ?'
        parametros.append('%' + numero.strip().replace('.', '').replace('-', '') + '%')
    if tribunal:
        sql += ' AND p.tribunal = ?'
        parametros.append(tribunal)
    if prioridade:
        sql += ' AND p.prioridade = ?'
        parametros.append(prioridade)
    with conectar() as conexao:
        registros = [dict(r) for r in conexao.execute(sql + ' ORDER BY p.id DESC', parametros)]
    agora = datetime.now(timezone.utc)
    for processo in registros:
        processo['atualizacao'] = status_atualizacao(processo, agora)
    return [p for p in registros if not atualizacao or p['atualizacao'] == atualizacao]


@router.get('/processos/{processo_id}', tags=['JM04 - Consulta de Processos'])
def detalhar_processo(processo_id: int):
    with conectar() as conexao:
        processo = conexao.execute('SELECT * FROM processos WHERE id = ?', (processo_id,)).fetchone()
        if processo is None:
            raise HTTPException(404, 'Processo não encontrado.')
        # Separa os acontecimentos judiciais das mudanças nos dados cadastrais.
        movimentos = conexao.execute('''SELECT m.*, c.origem FROM movimentacoes m
            JOIN coletas c ON c.id = m.coleta_id WHERE m.processo_id = ?
            ORDER BY m.data_evento DESC, m.id DESC''', (processo_id,)).fetchall()
        alteracoes = conexao.execute('''SELECT h.*, c.origem FROM historico_alteracoes h
            JOIN coletas c ON c.id = h.coleta_id WHERE h.processo_id = ?
            ORDER BY h.id DESC''', (processo_id,)).fetchall()
    return {'processo': dict(processo), 'movimentacoes': [dict(r) for r in movimentos],
            'alteracoes': [dict(r) for r in alteracoes]}


@router.get('/execucoes', tags=['JM05 - Histórico das Consultas'])
def listar_execucoes(tribunal: Literal['TJSC', 'TJPR'] | None = None):
    with conectar() as conexao:
        sql = 'SELECT * FROM execucoes'
        if tribunal:
            registros = conexao.execute(sql + ' WHERE tribunal = ? ORDER BY id DESC', (tribunal,))
        else:
            registros = conexao.execute(sql + ' ORDER BY id DESC')
        return [dict(r) for r in registros]


@router.get('/execucoes/{execucao_id}', tags=['JM05 - Histórico das Consultas'])
def detalhar_execucao(execucao_id: int):
    with conectar() as conexao:
        execucao = conexao.execute('SELECT * FROM execucoes WHERE id = ?', (execucao_id,)).fetchone()
        if execucao is None:
            raise HTTPException(404, 'Execução não encontrada.')
        # Não retorna o conteúdo bruto da coleta na tela de controle.
        coletas = conexao.execute('''SELECT c.id, c.processo_id, p.numero_cnj, p.instancia,
            c.origem, c.coletado_em, c.resultado, c.erro FROM coletas c
            JOIN processos p ON p.id = c.processo_id WHERE c.execucao_id = ? ORDER BY c.id''', (execucao_id,)).fetchall()
        erros = conexao.execute('''SELECT i.id, i.coleta_id, i.motivo, i.registrado_em FROM inconsistencias i
            JOIN coletas c ON c.id = i.coleta_id WHERE c.execucao_id = ? ORDER BY i.id''', (execucao_id,)).fetchall()
    return {'execucao': dict(execucao), 'coletas': [dict(r) for r in coletas], 'inconsistencias': [dict(r) for r in erros]}
