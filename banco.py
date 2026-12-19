import os
from contextlib import contextmanager
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))


def conectar():
    remoto = os.getenv("DB_HOST", "127.0.0.1") not in ("localhost", "127.0.0.1", "::1")
    ca = os.getenv("DB_SSL_CA")
    if remoto and os.getenv("APP_ENV") == "production" and not ca:
        raise RuntimeError("MySQL remoto em produção exige DB_SSL_CA e validação TLS.")
    tls = {"ssl_ca": ca, "ssl_verify_cert": True, "ssl_verify_identity": True} if ca else {}
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "hotel_app"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "sistema_hotel"),
        charset="utf8mb4",
        connection_timeout=5,
        autocommit=False,
        **tls,
    )


@contextmanager
def transacao():
    # Um erro desfaz todas as alterações da operação.
    conexao = conectar()
    cursor = conexao.cursor(dictionary=True)
    try:
        yield cursor
        conexao.commit()
    except Exception:
        conexao.rollback()
        raise
    finally:
        cursor.close()
        conexao.close()


def consultar(sql, valores=()):
    with transacao() as cursor:
        cursor.execute(sql, valores)
        return cursor.fetchall()


def executar(sql, valores=()):
    with transacao() as cursor:
        cursor.execute(sql, valores)
        return cursor.lastrowid
