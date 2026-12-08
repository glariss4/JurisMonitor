"""Importa uma amostra pública revisada, sem consultar o tribunal pela rede."""
import argparse
import json
from pathlib import Path
from datetime import datetime, timezone
from app.database import MODO, conectar, criar_tabelas
from app.collectors.eproc_manual import numero_cnj, normalizar_eproc
from app.tratamento import processar_coleta


def agora_utc():
    return datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')


def importar(resposta):
    if MODO != 'EPROC_MANUAL':
        raise ValueError('A importação exige JURIS_MODO=EPROC_MANUAL.')
    # Valida a estrutura antes de criar registros. A revisão dos dados pessoais é humana.
    if not isinstance(resposta, dict) or not {'numero', 'tribunal'} <= resposta.keys():
        raise ValueError('Arquivo de importação inválido.')
    tribunal = resposta['tribunal']
    numero = numero_cnj(resposta['numero'], tribunal)
    identidade = {'numero_cnj': numero, 'tribunal': tribunal, 'instancia': 1}
    normalizar_eproc(resposta, identidade)
    criar_tabelas()
    agora = agora_utc()
    with conectar() as con:
        con.execute('''INSERT INTO processos (numero_cnj, tribunal, instancia)
            VALUES (?, ?, 1) ON CONFLICT(numero_cnj, tribunal, instancia) DO NOTHING''', (numero, tribunal))
        processo = con.execute('SELECT * FROM processos WHERE numero_cnj=? AND tribunal=? AND instancia=1', (numero, tribunal)).fetchone()
        execucao = con.execute("INSERT INTO execucoes (tribunal,inicio,situacao) VALUES (?,?,'EM_EXECUCAO')", (tribunal, agora)).lastrowid
        coleta = con.execute('''INSERT INTO coletas (execucao_id,processo_id,origem,coletado_em,dados_origem,resultado)
            VALUES (?,?,?,?,?,'PENDENTE')''', (execucao, processo['id'], f'EPROC_MANUAL:{tribunal}', agora, json.dumps(resposta, ensure_ascii=False))).lastrowid
        con.execute('UPDATE processos SET ultima_tentativa=? WHERE id=?', (agora, processo['id']))
    try:
        novidades = processar_coleta(processo, coleta, resposta, agora)
    except Exception as erro:
        motivo = f'{type(erro).__name__}: importação não aplicada.'
        with conectar() as con:
            con.execute("UPDATE coletas SET resultado='ERRO',erro=? WHERE id=?", (motivo, coleta))
            con.execute('INSERT INTO inconsistencias (coleta_id,motivo,registrado_em) VALUES (?,?,?)', (coleta, motivo, agora_utc()))
            con.execute("UPDATE execucoes SET fim=?,situacao='ERRO',falhas=1 WHERE id=?", (agora_utc(), execucao))
        raise ValueError(motivo) from erro
    with conectar() as con:
        con.execute("UPDATE execucoes SET fim=?,situacao='CONCLUIDA',sucessos=1,novidades=? WHERE id=?", (agora_utc(), novidades, execucao))
    return novidades


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('arquivo', type=Path)
    args = parser.parse_args()
    try:
        resposta = json.loads(args.arquivo.read_text(encoding='utf-8-sig'))
        novas = importar(resposta)
        print(f'EPROC MANUAL | {resposta["tribunal"]} | {len(resposta["movimentos"])} movimento(s) na amostra | {novas} novo(s).')
    except (OSError, ValueError, TypeError, KeyError) as erro:
        parser.exit(1, f'Importação não concluída: {erro}\n')


if __name__ == '__main__':
    main()
