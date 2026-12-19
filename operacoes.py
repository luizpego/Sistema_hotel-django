"""Idempotência persistente contra reenvios e cliques repetidos em formulários."""

import re


def iniciar(cursor, token, usuario_id, escopo):
    if not re.fullmatch(r"[a-f0-9]{64}", token or ""):
        raise ValueError("Abra o formulário novamente antes de salvar.")
    # A chave única e o bloqueio funcionam entre threads e processos distintos.
    cursor.execute(
        """INSERT INTO operacoes (token,usuario_id,escopo) VALUES (%s,%s,%s)
        ON DUPLICATE KEY UPDATE token=token""",
        (token, usuario_id, escopo),
    )
    cursor.execute("SELECT * FROM operacoes WHERE token=%s FOR UPDATE", (token,))
    operacao = cursor.fetchone()
    if operacao["usuario_id"] != usuario_id or operacao["escopo"] != escopo:
        raise ValueError("Formulário inválido. Abra a página novamente.")
    return operacao["registro_id"]


def concluir(cursor, token, codigo):
    cursor.execute("UPDATE operacoes SET registro_id=%s WHERE token=%s", (codigo, token))
