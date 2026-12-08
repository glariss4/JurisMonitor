
import re
import sqlite3

from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.database import conectar


# Agrupa as funcionalidades do JM01 na API.
router = APIRouter(
    prefix="/processos",
    tags=["JM01 - Cadastro de Processos"]
)


# Define os campos e valores permitidos no cadastro.
class Processo(BaseModel):
    numero_cnj: str
    tribunal: Literal["TJSC", "TJPR"]
    instancia: Literal[1, 2]
    prioridade: Literal["ALTA", "NORMAL", "BAIXA"] = "NORMAL"
    ativo: bool = True


# Valida o formato e os dígitos verificadores do número CNJ.
# Esta validação não confirma a existência do processo no tribunal.
def validar_cnj(numero):

    numero = numero.strip()

    # Formato padrão: NNNNNNN-DD.AAAA.J.TR.OOOO
    formato = r"[0-9]{7}-[0-9]{2}\.[0-9]{4}\.[0-9]\.[0-9]{2}\.[0-9]{4}"

    # Remove a formatação, caso esteja no padrão esperado.
    if re.fullmatch(formato, numero):
        numero = re.sub(r"[.-]", "", numero)

    # O número deve possuir exatamente 20 dígitos.
    if not re.fullmatch(r"[0-9]{20}", numero):
        return False

    # Move os dígitos verificadores para o final.
    digitos = numero[:7] + numero[9:] + numero[7:9]

    # Validação matemática pelo módulo 97.
    return int(digitos) % 97 == 1


# POST: realiza o cadastro de um novo processo.
@router.post("/", status_code=201)
def novo_processo(dados: Processo):

    # Valida o número informado pelo usuário.
    if not validar_cnj(dados.numero_cnj):
        raise HTTPException(
            status_code=400,
            detail="Número do processo inválido."
        )

    # Armazena o número sem pontos e hífen para evitar duplicidades.
    numero = re.sub(r"[.-]", "", dados.numero_cnj.strip())

    # Códigos da Justiça Estadual e dos respectivos tribunais.
    tribunais = {
        "TJSC": "824",
        "TJPR": "816"
    }

    # Confere se o número corresponde ao tribunal selecionado.
    if numero[13:16] != tribunais[dados.tribunal]:
        raise HTTPException(
            status_code=400,
            detail="Tribunal incompatível com o número do processo."
        )

    try:
        with conectar() as conexao:

            # Grava o processo utilizando parâmetros SQL.
            # Evita inserir os dados diretamente no comando.
            cursor = conexao.execute("""
                INSERT INTO processos (
                    numero_cnj,
                    tribunal,
                    instancia,
                    prioridade,
                    ativo
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                numero,
                dados.tribunal,
                dados.instancia,
                dados.prioridade,
                int(dados.ativo)
            ))

            # Obtém o código interno do processo cadastrado.
            processo_id = cursor.lastrowid

    except sqlite3.IntegrityError as erro:

        # Trata a tentativa de cadastrar um processo duplicado.
        if erro.sqlite_errorname == "SQLITE_CONSTRAINT_UNIQUE":
            raise HTTPException(
                status_code=409,
                detail="Processo já cadastrado nesta instância."
            )

        # Repassa outros erros para não ocultar possíveis problemas.
        raise

    return {
        "mensagem": "Processo salvo com sucesso.",
        "id": processo_id
    }


# GET: retorna todos os processos cadastrados.
@router.get("/")
def listar_processos():

    with conectar() as conexao:

        # Apresenta os registros mais recentes primeiro.
        registros = conexao.execute("""
            SELECT *
            FROM processos
            ORDER BY id DESC
        """).fetchall()

    # Converte os registros do SQLite para o formato da API.
    return [dict(registro) for registro in registros]


# Define quais informações poderão ser alteradas após o cadastro.
class AlteracaoProcesso(BaseModel):
    prioridade: Literal["ALTA", "NORMAL", "BAIXA"]
    ativo: bool


# PATCH: altera informações de um processo já cadastrado.
@router.patch("/{processo_id}")
def alterar_processo(processo_id: int, dados: AlteracaoProcesso):

    with conectar() as conexao:

        # Atualiza somente a prioridade e o acompanhamento.
        cursor = conexao.execute("""
            UPDATE processos
               SET prioridade = ?,
                   ativo = ?
             WHERE id = ?
        """, (
            dados.prioridade,
            int(dados.ativo),
            processo_id
        ))

        # Verifica se o processo informado existe no banco.
        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=404,
                detail="Processo não encontrado."
            )

    return {
        "mensagem": "Processo atualizado com sucesso."
    }
