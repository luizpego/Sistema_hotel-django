import os
from contextlib import contextmanager
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv

from politicas import ambiente

load_dotenv(Path(__file__).with_name(".env"))


def conectar(administrativo=False, banco=None):
    producao = ambiente() == "production"
    usuario = os.getenv("DB_USER", "hotel_app")
    senha = os.getenv("DB_PASSWORD", "")
    if administrativo:
        # Credenciais administrativas são fornecidas apenas ao processo CLI.
        admin = os.getenv("DB_ADMIN_USER")
        if producao and (not admin or admin == usuario or not os.getenv("DB_ADMIN_PASSWORD")):
            raise RuntimeError(
                "Operação administrativa exige DB_ADMIN_USER e DB_ADMIN_PASSWORD exclusivos no terminal."
            )
        usuario = admin or usuario
        senha = os.getenv("DB_ADMIN_PASSWORD", senha)
    remoto = os.getenv("DB_HOST", "127.0.0.1") not in ("localhost", "127.0.0.1", "::1")
    ca = os.getenv("DB_SSL_CA")
    if remoto and producao and not ca:
        raise RuntimeError("MySQL remoto em produção exige DB_SSL_CA e validação TLS.")
    tls = {"ssl_ca": ca, "ssl_verify_cert": True, "ssl_verify_identity": True} if ca else {}
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=usuario,
        password=senha,
        database=banco or os.getenv("DB_NAME", "sistema_hotel"),
        charset="utf8mb4",
        connection_timeout=5,
        autocommit=False,
        **tls,
    )


@contextmanager
def transacao(administrativo=False):
    # Um erro desfaz todas as alterações da operação.
    conexao = conectar(administrativo=administrativo)
    cursor = None
    try:
        cursor = conexao.cursor(dictionary=True)
        yield cursor
        conexao.commit()
    except Exception:
        conexao.rollback()
        raise
    finally:
        try:
            if cursor is not None:
                cursor.close()
        finally:
            conexao.close()


def consultar(sql, valores=()):
    with transacao() as cursor:
        cursor.execute(sql, valores)
        return cursor.fetchall()


def executar(sql, valores=()):
    with transacao() as cursor:
        cursor.execute(sql, valores)
        return cursor.lastrowid
