"""Minimização nas listas. Dados completos continuam disponíveis na edição autorizada."""

import re


def mascarar_cpf(valor):
    digitos = re.sub(r"\D", "", str(valor or ""))
    return "***.***.***-" + digitos[-2:] if len(digitos) == 11 else "Não informado"


def mascarar_telefone(valor):
    digitos = re.sub(r"\D", "", str(valor or ""))
    return "(**) *****-" + digitos[-4:] if len(digitos) >= 10 else "Não informado"


def registrar_filtros(app):
    app.add_template_filter(mascarar_cpf, "cpf_resumido")
    app.add_template_filter(mascarar_telefone, "telefone_resumido")
