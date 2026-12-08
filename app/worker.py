import argparse
import json
import os
import time
from datetime import datetime, timedelta, timezone

from app.database import conectar, criar_tabelas, MODO
from app.collectors import tjsc, tjpr, datajud
from app.tratamento import processar_coleta

# Frequências propostas no plano de implementação, em horas.
INTERVALOS = {'ALTA': 1, 'NORMAL': 24, 'BAIXA': 168}
COLETORES = ({'TJSC': datajud.coletar, 'TJPR': datajud.coletar}
             if MODO == 'DATAJUD' else {'TJSC': tjsc.coletar, 'TJPR': tjpr.coletar})


def agora_utc():
    return datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')


def ler_horario(valor):
    return datetime.fromisoformat(valor).replace(tzinfo=timezone.utc)


def selecionar_pendentes(forcar=False):
    """Seleciona processos ativos cuja próxima consulta já está prevista."""
    with conectar() as conexao:
        processos = conexao.execute('SELECT * FROM processos WHERE ativo = 1 ORDER BY id').fetchall()
    agora = datetime.now(timezone.utc)
    pendentes = []
    for processo in processos:
        if not forcar:
            tentativa = processo['ultima_tentativa']
            sucesso = processo['ultima_consulta_sucesso']
            # Evita repetir tentativas muito próximas, inclusive em caso de falha.
            if tentativa and agora - ler_horario(tentativa) < timedelta(minutes=5):
                continue
            if sucesso and agora - ler_horario(sucesso) < timedelta(hours=INTERVALOS[processo['prioridade']]):
                continue
        pendentes.append(processo)
    return pendentes


def executar_ciclo(forcar=False):
    if MODO == 'EPROC_MANUAL':
        raise ValueError('O EPROC manual não realiza consultas automáticas. Use app.importar_eproc.')
    processos = selecionar_pendentes(forcar)
    if not processos:
        print('Nenhum processo ativo precisa ser consultado agora.')
        return
    for tribunal, coletar in COLETORES.items():
        grupo = [p for p in processos if p['tribunal'] == tribunal]
        if not grupo:
            continue
        with conectar() as conexao:
            execucao_id = conexao.execute('''INSERT INTO execucoes (tribunal, inicio, situacao)
                VALUES (?, ?, 'EM_EXECUCAO')''', (tribunal, agora_utc())).lastrowid
        sucessos = falhas = novidades = 0
        for processo in grupo:
            agora = agora_utc()
            with conectar() as conexao:
                # Registra a tentativa mesmo que a leitura da fonte falhe.
                conexao.execute('UPDATE processos SET ultima_tentativa = ? WHERE id = ?', (agora, processo['id']))
                coleta_id = conexao.execute('''INSERT INTO coletas
                    (execucao_id, processo_id, origem, coletado_em, resultado)
                    VALUES (?, ?, ?, ?, 'PENDENTE')''',
                    (execucao_id, processo['id'], f'{MODO}:{tribunal}', agora)).lastrowid
            try:
                if MODO == 'DATAJUD':
                    time.sleep(1)  # Evita consultas consecutivas imediatas.
                resposta = coletar(processo)
                # Preserva os campos permitidos da fonte para rastreabilidade.
                with conectar() as conexao:
                    conexao.execute('UPDATE coletas SET dados_origem = ? WHERE id = ?',
                                    (json.dumps(resposta, ensure_ascii=False), coleta_id))
                novidades += processar_coleta(processo, coleta_id, resposta, agora)
                sucessos += 1
            except Exception as erro:
                # A falha de um processo não interrompe os demais.
                motivo = f'{type(erro).__name__}: {erro}'
                with conectar() as conexao:
                    conexao.execute("UPDATE coletas SET resultado = 'ERRO', erro = ? WHERE id = ?",
                                    (motivo, coleta_id))
                    conexao.execute('INSERT INTO inconsistencias (coleta_id, motivo, registrado_em) VALUES (?, ?, ?)',
                                    (coleta_id, motivo, agora_utc()))
                falhas += 1
                print(f'[{tribunal}] Processo {processo["id"]}: {motivo}')
        situacao = 'PARCIAL' if sucessos and falhas else 'ERRO' if falhas else 'CONCLUIDA'
        with conectar() as conexao:
            conexao.execute('''UPDATE execucoes SET fim = ?, situacao = ?, sucessos = ?, falhas = ?, novidades = ?
                WHERE id = ?''', (agora_utc(), situacao, sucessos, falhas, novidades, execucao_id))
        print(f'[{tribunal}] {situacao}: {sucessos} sucesso(s), {falhas} falha(s), {novidades} nova(s) movimentação(ões).')


def main():
    parser = argparse.ArgumentParser(description='JurisMonitor - automação de demonstração')
    opcoes = parser.add_mutually_exclusive_group()
    opcoes.add_argument('--forcar', action='store_true', help='Consulta os ativos sem aguardar o intervalo (somente teste).')
    opcoes.add_argument('--continuo', action='store_true', help='Verifica a cada 60 segundos quais processos precisam de consulta.')
    args = parser.parse_args()
    if MODO == 'EPROC_MANUAL':
        parser.error('Use app.importar_eproc para importar a consulta pública manual.')
    criar_tabelas()
    if MODO == 'DATAJUD':
        if not os.getenv('DATAJUD_API_KEY', '').strip():
            parser.error('Configure DATAJUD_API_KEY antes da execução.')
        if args.continuo:
            parser.error('Modo DataJud inicial: execute somente ciclos avulsos.')
        print('JurisMonitor | DATAJUD | Fonte alternativa ao EPROC')
    else:
        print('JurisMonitor | MODO DEMONSTRAÇÃO | Nenhuma consulta real ao tribunal')
    if args.continuo:
        try:
            while True:
                executar_ciclo()
                time.sleep(60)
        except KeyboardInterrupt:
            print('\nAutomação encerrada.')
    else:
        executar_ciclo(args.forcar)


if __name__ == '__main__':
    main()
