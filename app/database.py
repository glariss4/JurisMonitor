import os
import sqlite3
from pathlib import Path
from contextlib import contextmanager

BASE_DIR = Path(__file__).resolve().parent.parent
# Os ambientes usam bancos distintos para evitar misturar dados.
MODO = os.getenv('JURIS_MODO', 'DEMO').strip().upper()
if MODO not in ('DEMO', 'DATAJUD', 'EPROC_MANUAL'):
    raise ValueError('JURIS_MODO deve ser DEMO, DATAJUD ou EPROC_MANUAL.')

if MODO == 'DATAJUD':
    DB_PATH = BASE_DIR / 'data' / 'jurismonitor_real.db'
elif MODO == 'EPROC_MANUAL':
    DB_PATH = BASE_DIR / 'data' / 'jurismonitor_eproc.db'
else:
    DB_PATH = Path(os.getenv('JURIS_DB_PATH', str(BASE_DIR / 'data' / 'jurismonitor.db')))
    if DB_PATH.resolve() in {(BASE_DIR / 'data' / nome).resolve() for nome in ('jurismonitor_real.db', 'jurismonitor_eproc.db')}:
        raise ValueError('O modo DEMO não pode usar o banco real.')


@contextmanager
def conectar():
    """Abre a conexão e confirma ou desfaz as gravações."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conexao = sqlite3.connect(DB_PATH, timeout=10)
    conexao.row_factory = sqlite3.Row
    try:
        conexao.execute('PRAGMA foreign_keys = ON')
        yield conexao
        conexao.commit()
    except Exception:
        conexao.rollback()
        raise
    finally:
        conexao.close()


def criar_tabelas():
    # IF NOT EXISTS preserva as tabelas e registros já existentes.
    with conectar() as conexao:
        conexao.executescript('''
            CREATE TABLE IF NOT EXISTS processos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                numero_cnj TEXT NOT NULL,
                tribunal TEXT NOT NULL CHECK (tribunal IN ('TJSC', 'TJPR')),
                instancia INTEGER NOT NULL CHECK (instancia IN (1, 2)),
                prioridade TEXT NOT NULL DEFAULT 'NORMAL'
                    CHECK (prioridade IN ('ALTA', 'NORMAL', 'BAIXA')),
                ativo INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1)),
                classe TEXT,
                vara TEXT,
                situacao TEXT,
                cadastrado_em TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                ultima_consulta_sucesso TEXT,
                ultima_tentativa TEXT,
                UNIQUE (numero_cnj, tribunal, instancia)
            );

            -- Uma execução reúne as consultas de um tribunal.
            CREATE TABLE IF NOT EXISTS execucoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tribunal TEXT NOT NULL,
                inicio TEXT NOT NULL,
                fim TEXT,
                situacao TEXT NOT NULL,
                sucessos INTEGER NOT NULL DEFAULT 0,
                falhas INTEGER NOT NULL DEFAULT 0,
                novidades INTEGER NOT NULL DEFAULT 0
            );

            -- Registra cada tentativa e os dados de origem permitidos.
            CREATE TABLE IF NOT EXISTS coletas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                execucao_id INTEGER NOT NULL REFERENCES execucoes(id),
                processo_id INTEGER NOT NULL REFERENCES processos(id),
                origem TEXT NOT NULL,
                coletado_em TEXT NOT NULL,
                dados_origem TEXT,
                resultado TEXT NOT NULL,
                erro TEXT
            );

            -- Movimentações não podem ser repetidas no mesmo processo.
            CREATE TABLE IF NOT EXISTS movimentacoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                processo_id INTEGER NOT NULL REFERENCES processos(id),
                coleta_id INTEGER NOT NULL REFERENCES coletas(id),
                chave_evento TEXT NOT NULL,
                data_evento TEXT,
                descricao TEXT NOT NULL,
                relevancia TEXT NOT NULL,
                identificado_em TEXT NOT NULL,
                UNIQUE (processo_id, chave_evento)
            );

            -- Guarda os valores antigos e novos das informações alteradas.
            CREATE TABLE IF NOT EXISTS historico_alteracoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                processo_id INTEGER NOT NULL REFERENCES processos(id),
                coleta_id INTEGER NOT NULL REFERENCES coletas(id),
                campo TEXT NOT NULL,
                valor_anterior TEXT,
                valor_novo TEXT,
                identificado_em TEXT NOT NULL
            );

            -- Dados incorretos e falhas ficam disponíveis para investigação.
            CREATE TABLE IF NOT EXISTS inconsistencias (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                coleta_id INTEGER NOT NULL REFERENCES coletas(id),
                motivo TEXT NOT NULL,
                registrado_em TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_coletas_execucao ON coletas(execucao_id);
            CREATE INDEX IF NOT EXISTS idx_coletas_processo ON coletas(processo_id);
            CREATE INDEX IF NOT EXISTS idx_historico_processo ON historico_alteracoes(processo_id);
            CREATE INDEX IF NOT EXISTS idx_inconsistencias_coleta ON inconsistencias(coleta_id);
        ''')
