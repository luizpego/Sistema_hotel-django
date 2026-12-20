"""Configuração explícita e política de senhas para novos acessos."""

import os

import click
from zxcvbn import zxcvbn


def ambiente():
    valor = os.getenv("APP_ENV", "local")
    if valor not in ("local", "production", "test"):
        raise RuntimeError("APP_ENV deve ser local, test ou production; valor desconhecido recusado.")
    return valor


def opcao(nome, padrao=False):
    valor = os.getenv(nome, "1" if padrao else "0")
    if valor not in ("0", "1"):
        raise RuntimeError(f"{nome} aceita somente 0 ou 1.")
    return valor == "1"


def validar_senha(senha, login):
    # Avaliação local: a senha nunca é enviada a serviços externos nem registrada.
    if not 15 <= len(senha) <= 128:
        raise click.ClickException(
            "Use uma senha exclusiva com 15 a 128 caracteres; uma frase longa é adequada."
        )
    avaliacao = zxcvbn(
        senha, user_inputs=[login, "hotel", "barbosa", "recepcao", "administrador"], max_length=128
    )
    if avaliacao["score"] < 3:
        raise click.ClickException(
            "Senha previsível. Escolha uma frase mais longa e exclusiva, sem sequências ou repetições."
        )
