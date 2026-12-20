"""Auditoria mínima: IDs e eventos, nunca CPF, senha ou conteúdo de formulários."""

import getpass
import os
import re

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
    auditoria_id = cursor.lastrowid
    requisicao = g.get("requisicao_id") if has_request_context() else None
    operador = "" if has_request_context() else (os.getenv("AUDIT_OPERATOR") or getpass.getuser())
    operador = re.sub(r"[\x00-\x1f\x7f]", "", operador)[:100]
    cursor.execute(
        """INSERT INTO auditoria_contexto (auditoria_id,requisicao_id,operador)
        VALUES (%s,%s,%s)""",
        (auditoria_id, requisicao, operador),
    )
