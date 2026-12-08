"""Reconstrói os dados tratados a partir das coletas armazenadas, sem acesso externo."""
import argparse
import json
from datetime import datetime, timezone

from app.database import MODO, conectar, criar_tabelas
from app.tratamento import normalizar, classificar_movimentacao


def agora_utc():
    return datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')


def criar_auditoria():
    with conectar() as con:
        con.execute('''CREATE TABLE IF NOT EXISTS reprocessamentos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            processo_id INTEGER NOT NULL REFERENCES processos(id),
            executado_em TEXT NOT NULL,
            resultado TEXT NOT NULL,
            coletas INTEGER NOT NULL DEFAULT 0,
            movimentacoes INTEGER NOT NULL DEFAULT 0,
            alteracoes INTEGER NOT NULL DEFAULT 0,
            motivo TEXT
        )''')


def registrar(con, processo_id, resultado, coletas=0, movimentos=0, alteracoes=0, motivo=None):
    con.execute('''INSERT INTO reprocessamentos
        (processo_id, executado_em, resultado, coletas, movimentacoes, alteracoes, motivo)
        VALUES (?, ?, ?, ?, ?, ?, ?)''',
        (processo_id, agora_utc(), resultado, coletas, movimentos, alteracoes, motivo))


def reconstruir(processo_id, aplicar=False):
    """Valida todo o histórico antes de substituir a visão tratada do processo."""
    with conectar() as con:
        # Impede que o worker altere os dados no meio da reconstrução aplicada.
        con.execute('BEGIN IMMEDIATE' if aplicar else 'BEGIN')
        processo = con.execute('SELECT * FROM processos WHERE id = ?', (processo_id,)).fetchone()
        if processo is None:
            raise ValueError('Processo não encontrado.')
        coletas = con.execute('''SELECT * FROM coletas WHERE processo_id = ?
            ORDER BY coletado_em, id''', (processo_id,)).fetchall()
        if any(c['resultado'] == 'PENDENTE' for c in coletas):
            raise ValueError('Há coleta pendente; encerre a automação e revise a execução.')
        if any(c['resultado'] == 'SUCESSO' and not c['dados_origem'] for c in coletas):
            raise ValueError('Existe coleta válida sem conteúdo de origem.')
        # Falhas de comunicação não possuem resposta para tratar novamente.
        coletas = [c for c in coletas if c['dados_origem'] is not None]
        if not coletas:
            if aplicar:
                registrar(con, processo_id, 'SEM_DADOS')
            return 'SEM_DADOS', 0, 0, 0

        estado = dict.fromkeys(('classe', 'vara', 'situacao'))
        eventos = {}
        historico = []
        for coleta in coletas:
            try:
                if coleta['origem'] != f"{MODO}:{processo['tribunal']}":
                    raise ValueError('Origem incompatível com o ambiente.')
                dados, movimentos = normalizar(json.loads(coleta['dados_origem']), processo)
                for campo, valor in dados.items():
                    if estado[campo] != valor:
                        historico.append((processo_id, coleta['id'], campo, estado[campo],
                                          valor, coleta['coletado_em']))
                        estado[campo] = valor
                for chave, data, descricao in movimentos:
                    anterior = eventos.get(chave)
                    if anterior is not None:
                        if anterior[3:5] != (data, descricao):
                            raise ValueError('Mesma chave de movimentação com conteúdo diferente.')
                        continue
                    eventos[chave] = (processo_id, coleta['id'], chave, data, descricao,
                                      classificar_movimentacao(descricao), coleta['coletado_em'])
            except (ValueError, TypeError, KeyError, AttributeError) as erro:
                # Não inclui o conteúdo da resposta na mensagem de auditoria.
                raise ValueError(f"Coleta {coleta['id']}: dados incompatíveis ({type(erro).__name__}).") from erro

        if aplicar:
            # Tudo ocorre em uma transação: qualquer falha desfaz a substituição.
            con.execute('DELETE FROM movimentacoes WHERE processo_id = ?', (processo_id,))
            con.execute('DELETE FROM historico_alteracoes WHERE processo_id = ?', (processo_id,))
            con.executemany('''INSERT INTO movimentacoes
                (processo_id, coleta_id, chave_evento, data_evento, descricao, relevancia, identificado_em)
                VALUES (?, ?, ?, ?, ?, ?, ?)''', eventos.values())
            con.executemany('''INSERT INTO historico_alteracoes
                (processo_id, coleta_id, campo, valor_anterior, valor_novo, identificado_em)
                VALUES (?, ?, ?, ?, ?, ?)''', historico)
            # Não altera as datas das consultas externas, nem os resultados originais.
            con.execute('UPDATE processos SET classe = ?, vara = ?, situacao = ? WHERE id = ?',
                        (estado['classe'], estado['vara'], estado['situacao'], processo_id))
            registrar(con, processo_id, 'SUCESSO', len(coletas), len(eventos), len(historico))
        return 'SUCESSO', len(coletas), len(eventos), len(historico)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--processo', type=int, help='Código interno do processo; padrão: todos.')
    parser.add_argument('--aplicar', action='store_true', help='Grava a reconstrução; sem a opção, apenas simula.')
    args = parser.parse_args()
    criar_tabelas()
    if args.aplicar:
        criar_auditoria()
    with conectar() as con:
        ids = [r['id'] for r in con.execute('SELECT id FROM processos ORDER BY id')]
    if args.processo is not None:
        if args.processo not in ids:
            parser.error('Código interno não encontrado.')
        ids = [args.processo]
    print(f"JurisMonitor | {MODO} | {'APLICAR' if args.aplicar else 'SIMULAR'} | Sem consulta externa")
    falhas = 0
    for processo_id in ids:
        try:
            resultado, coletas, movimentos, alteracoes = reconstruir(processo_id, args.aplicar)
            print(f'Processo {processo_id}: {resultado} | {coletas} coleta(s), '
                  f'{movimentos} movimentação(ões), {alteracoes} alteração(ões).')
        except Exception as erro:
            falhas += 1
            motivo = str(erro) if isinstance(erro, ValueError) else type(erro).__name__
            if args.aplicar:
                with conectar() as con:
                    registrar(con, processo_id, 'ERRO', motivo=motivo)
            print(f'Processo {processo_id}: ERRO | {motivo}')
    return 1 if falhas else 0


if __name__ == '__main__':
    raise SystemExit(main())
