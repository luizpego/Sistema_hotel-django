"""Prepara SOMENTE a infraestrutura MySQL descartável dos testes.

Exige confirmação explícita e recria test_restore_seguranca. Não usar no hotel.
"""

import os
import re
from pathlib import Path

import mysql.connector


def preparar():
    nome = os.getenv("DB_NAME", "")
    usuario = os.getenv("DB_USER", "")
    if (
        os.getenv("TEST_INFRA_CONFIRM") != "1"
        or os.getenv("APP_ENV") == "production"
        or not re.fullmatch(r"test_[a-zA-Z0-9_]+", nome)
        or not re.fullmatch(r"[a-zA-Z0-9_]+", usuario)
    ):
        raise RuntimeError("Confirme uma infraestrutura descartável test_ antes de preparar as permissões.")
    raiz = Path(__file__).resolve().parents[1]
    conexao = mysql.connector.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        user="root",
        password=os.environ["TEST_MYSQL_ROOT_PASSWORD"],
        database=nome,
        autocommit=True,
    )
    try:
        cursor = conexao.cursor()
        try:
            for sql in (raiz / "banco.sql").read_text(encoding="utf-8").split(";"):
                if sql.strip():
                    cursor.execute(sql)
            for conta in ("hotel_app", "hotel_operador", "hotel_migracao"):
                cursor.execute(
                    "CREATE USER IF NOT EXISTS %s@%s IDENTIFIED BY %s",
                    (conta, "%", os.environ["DB_PASSWORD"]),
                )
            modelo = (raiz / "deploy/permissoes.sql").read_text(encoding="utf-8")
            modelo = modelo.replace("sistema_hotel", nome).replace("@'localhost'", "@'%'")
            for sql in modelo.split(";"):
                if sql.strip():
                    cursor.execute(sql)
            # Este nome é fixo e reservado exclusivamente à restauração descartável.
            cursor.execute("DROP DATABASE IF EXISTS test_restore_seguranca")
            cursor.execute("CREATE DATABASE test_restore_seguranca CHARACTER SET utf8mb4")
            cursor.execute("SELECT host FROM mysql.user WHERE user=%s", (usuario,))
            for (host,) in cursor.fetchall():
                cursor.execute("GRANT ALL ON test_restore_seguranca.* TO %s@%s", (usuario, host))
        finally:
            cursor.close()
    finally:
        conexao.close()


if __name__ == "__main__":
    preparar()
