"""Paginação no banco: listas não precisam carregar todo o histórico na memória."""

from flask import abort, request, url_for

from banco import consultar


def consultar_pagina(sql, valores=()):
    try:
        atual = int(request.args.get("p", 1))
        if atual < 1 or atual > 1000000:
            raise ValueError
    except (ValueError, TypeError):
        abort(400)
    total = consultar(f"SELECT COUNT(*) AS total FROM ({sql}) AS contagem", valores)[0]["total"]
    paginas = max(1, (total + 24) // 25)
    atual = min(atual, paginas)
    registros = consultar(sql + " LIMIT %s OFFSET %s", tuple(valores) + (25, (atual - 1) * 25))
    parametros = request.args.to_dict()
    parametros.pop("editar", None)

    def link(numero):
        return url_for(request.endpoint, **dict(parametros, p=numero))

    return registros, {
        "atual": atual,
        "paginas": paginas,
        "total": total,
        "anterior": link(atual - 1) if atual > 1 else None,
        "proxima": link(atual + 1) if atual < paginas else None,
    }
