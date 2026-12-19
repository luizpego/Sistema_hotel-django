"""Regras financeiras independentes das telas, com Decimal e bloqueios no MySQL."""

from auditoria import registrar
from banco import transacao
from operacoes import concluir, iniciar
from relogio import agora
from validacao import dinheiro, inteiro


def registrar_pagamento(dados, usuario_id):
    codigo = inteiro(dados.get("reserva_id"), "Reserva")
    valor = dinheiro(dados.get("valor"))
    forma, status = dados.get("forma"), dados.get("status")
    if forma not in ("Dinheiro", "Cartao", "PIX", "Transferencia") or status not in ("Pago", "Pendente"):
        raise ValueError("Selecione forma e situação válidas.")
    token = dados.get("operacao_token")
    with transacao() as cursor:
        anterior = iniciar(cursor, token, usuario_id, "pagamento")
        if anterior:
            return anterior
        cursor.execute("SELECT * FROM reservas WHERE id=%s FOR UPDATE", (codigo,))
        reserva = cursor.fetchone()
        if not reserva or reserva["status"] == "cancelada":
            raise ValueError("Selecione uma reserva válida.")
        cursor.execute("SELECT valor FROM pagamentos WHERE reserva_id=%s FOR UPDATE", (codigo,))
        acumulado = sum(item["valor"] for item in cursor.fetchall())
        if acumulado + valor > reserva["total"]:
            raise ValueError("Os pagamentos e pendências não podem exceder o total da reserva.")
        cursor.execute(
            """INSERT INTO pagamentos (reserva_id,valor,forma,status,recebido_em)
            VALUES (%s,%s,%s,%s,%s)""",
            (codigo, valor, forma, status, agora() if status == "Pago" else None),
        )
        pagamento_id = cursor.lastrowid
        concluir(cursor, token, pagamento_id)
        registrar(cursor, "pagamento.registrado", "pagamentos", pagamento_id, usuario_id=usuario_id)
        return pagamento_id
