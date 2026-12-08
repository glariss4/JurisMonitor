"""Prepara os exemplos fictícios usados na demonstração do JurisMonitor."""
from app.database import MODO, conectar, criar_tabelas

EXEMPLOS = [
    ('00000013420268240000', 'TJSC', 1, 'ALTA'),
    ('00000013420268240000', 'TJSC', 2, 'NORMAL'),
    ('00000015620268160000', 'TJPR', 1, 'NORMAL'),
]


def main():
    # Impede que exemplos sejam gravados na base de dados real.
    if MODO != 'DEMO':
        raise SystemExit('Os exemplos só podem ser cadastrados no modo DEMO.')
    criar_tabelas()
    with conectar() as conexao:
        antes = conexao.total_changes
        conexao.executemany('''INSERT INTO processos
            (numero_cnj, tribunal, instancia, prioridade)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(numero_cnj, tribunal, instancia) DO NOTHING''', EXEMPLOS)
        novos = conexao.total_changes - antes
    print(f'JurisMonitor | DEMO | {novos} exemplo(s) cadastrado(s).')


if __name__ == '__main__':
    main()
