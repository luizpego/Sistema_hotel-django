"""Auditoria mínima: IDs e eventos, nunca CPF, senha ou conteúdo de formulários."""

from flask import g, has_request_context

from relogio import agora


def registrar(cursor, evento, entidade="", codigo=None, usuario_id=None):
    if usuario_id is None and has_request_context() and g.get("usuario"):
        usuario_id = g.usuario["id"]
    # Usar o cursor da operação torna o evento atômico com a alteração auditada.
    cursor.execute(
        """INSERT INTO auditoria (usuario_id,evento,entidade,registro_id,criado_em)
        VALUES (%s,%s,%s,%s,%s)""",
        (usuario_id, evento, entidade, codigo, agora()),
    )
