"""Entrada WSGI com endereço local e confiança de proxy validada no Waitress."""

import argparse
import os
from pathlib import Path

from dotenv import load_dotenv
from waitress import serve

from politicas import ambiente


def configuracao(app):
    if app.config.get("PRODUCTION") and any(
        os.getenv(chave)
        for chave in ("DB_ADMIN_USER", "DB_ADMIN_PASSWORD", "BACKUP_ENCRYPTION_KEY", "ADMIN_INITIAL_PASSWORD")
    ):
        raise RuntimeError(
            "O serviço web não pode herdar credenciais administrativas, de backup ou de cadastro inicial."
        )
    opcoes = dict(
        host="127.0.0.1",
        port=5000,
        threads=4,
        connection_limit=100,
        channel_timeout=30,
        max_request_body_size=64 * 1024,
        max_request_header_size=16 * 1024,
        expose_tracebacks=False,
        clear_untrusted_proxy_headers=True,
        ident="hotel",
    )
    if app.config["TRUST_PROXY"]:
        proxy = os.getenv("TRUSTED_PROXY", "127.0.0.1")
        if proxy not in ("127.0.0.1", "::1"):
            raise RuntimeError("Este perfil aceita somente um proxy local explícito, sem curingas.")
        opcoes.update(
            trusted_proxy=proxy,
            trusted_proxy_count=1,
            trusted_proxy_headers={"x-forwarded-for", "x-forwarded-proto"},
        )
    return opcoes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--producao", action="store_true", help="Recusa iniciar fora do modo production.")
    args = parser.parse_args()
    load_dotenv(Path(__file__).with_name(".env"))
    if args.producao and ambiente() != "production":
        parser.error("--producao exige APP_ENV=production configurado explicitamente.")
    from app import app

    serve(app, **configuracao(app))


if __name__ == "__main__":
    main()
