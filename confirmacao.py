"""Dados legíveis para conferir uma ação antes de confirmar o POST original."""

from banco import consultar


def detalhes(endpoint, argumentos, formulario):
    if endpoint == "situacao":
        tabela = argumentos["modulo"]  # Já validada pela lista fixa no middleware.
        coluna = "numero" if tabela == "quartos" else "nome"
        registros = consultar(
            f"SELECT {coluna} AS nome,ativo FROM {tabela} WHERE id=%s", (argumentos["codigo"],)
        )
        if not registros:
            return []
        item = registros[0]
        return [("Cadastro", str(item["nome"])), ("Alteração", "Desativar" if item["ativo"] else "Reativar")]
    if endpoint == "confirmar_pagamento":
        registros = consultar(
            """SELECT p.valor,p.reserva_id,c.nome,q.numero FROM pagamentos p
            JOIN reservas r ON r.id=p.reserva_id JOIN clientes c ON c.id=r.cliente_id
            JOIN quartos q ON q.id=r.quarto_id WHERE p.id=%s""",
            (argumentos["codigo"],),
        )
        if not registros:
            return []
        item = registros[0]
        valor = format(item["valor"], ".2f").replace(".", ",")
        return [("Hóspede", item["nome"]), ("Quarto", item["numero"]), ("Recebimento em reais", valor)]
    codigo = argumentos.get("codigo") if endpoint == "acao_reserva" else formulario.get("reserva_id")
    # Conversão impede o conector de receber um identificador arbitrariamente longo.
    try:
        codigo = int(codigo)
        if not 1 <= codigo <= 2147483647:
            return []
    except (TypeError, ValueError):
        return []
    registros = consultar(
        """SELECT c.nome,q.numero,r.entrada,r.saida FROM reservas r
        JOIN clientes c ON c.id=r.cliente_id JOIN quartos q ON q.id=r.quarto_id WHERE r.id=%s""",
        (codigo,),
    )
    if not registros:
        return []
    item = registros[0]
    return [
        ("Hóspede", item["nome"]),
        ("Quarto", item["numero"]),
        ("Entrada prevista", item["entrada"].strftime("%d/%m/%Y")),
        ("Saída prevista", item["saida"].strftime("%d/%m/%Y")),
    ]
