"""Backup lógico autenticado, sem gravar dados pessoais em arquivo temporário aberto.

Usa Fernet da biblioteca cryptography. Limite deliberado de 32 MiB por snapshot:
para bases maiores, usar solução de backup gerenciada e testada pelo operador.
Restauração aceita somente banco vazio separado; nunca limpa o banco do hotel.
"""

import json
import os
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import click
import mysql.connector
from cryptography.fernet import Fernet, InvalidToken

from auditoria import registrar
from banco import conectar, transacao

TABELAS = (
    "clientes",
    "quartos",
    "funcionarios",
    "usuarios",
    "usuario_mfa",
    "reservas",
    "pagamentos",
    "operacoes",
    "auditoria",
    "auditoria_contexto",
)
LIMITE = 32 * 1024 * 1024
RAIZ = Path(__file__).resolve().parent


def cofre():
    chave = os.getenv("BACKUP_ENCRYPTION_KEY", "")
    if not chave or chave == os.getenv("MFA_ENCRYPTION_KEY") or chave == os.getenv("SECRET_KEY"):
        raise ValueError("Configure uma BACKUP_ENCRYPTION_KEY exclusiva e guarde-a fora dos backups.")
    try:
        return Fernet(chave.encode("ascii"))
    except (ValueError, UnicodeError):
        raise ValueError("BACKUP_ENCRYPTION_KEY inválida.") from None


def serializar(valor):
    if isinstance(valor, Decimal):
        return str(valor)
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    raise TypeError("Tipo não suportado pelo formato de backup.")


def snapshot():
    dados = {
        "formato": 1,
        "criado_utc": datetime.now(timezone.utc).isoformat(),
        "banco": os.getenv("DB_NAME", "sistema_hotel"),
        "tabelas": {},
    }
    conexao = conectar(administrativo=True)
    tamanho = 0
    try:
        # Um único snapshot consistente das tabelas InnoDB. Não executar migrações em paralelo.
        conexao.start_transaction(isolation_level="REPEATABLE READ", consistent_snapshot=True, readonly=True)
        cursor = conexao.cursor()
        try:
            for tabela in TABELAS:
                cursor.execute(f"SELECT * FROM {tabela}")
                colunas = [c[0] for c in cursor.description]
                linhas = []
                while lote := cursor.fetchmany(200):
                    convertido = json.loads(json.dumps(lote, default=serializar, allow_nan=False))
                    tamanho += len(json.dumps(convertido, ensure_ascii=False).encode("utf-8"))
                    if tamanho > LIMITE:
                        raise ValueError(
                            "Base acima do limite de 32 MiB. Use backup gerenciado de maior capacidade."
                        )
                    linhas.extend(convertido)
                dados["tabelas"][tabela] = {"colunas": colunas, "linhas": linhas}
        finally:
            cursor.close()
        conexao.commit()
    finally:
        conexao.close()
    corpo = json.dumps(dados, ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(corpo) > LIMITE:
        raise ValueError("Base acima do limite de 32 MiB.")
    return corpo


def criar(destino):
    destino = Path(destino).resolve()
    if destino.is_relative_to(RAIZ):
        raise ValueError("Guarde backups fora da pasta do aplicativo e de qualquer diretório público.")
    cifra = cofre()  # Valida a chave antes de consultar dados.
    cifrado = cifra.encrypt(snapshot())
    destino.parent.mkdir(parents=True, exist_ok=True)
    # O_EXCL evita sobrescrever um backup existente. O arquivo já nasce cifrado.
    descritor = os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descritor, "wb") as arquivo:
        arquivo.write(cifrado)
        arquivo.flush()
        os.fsync(arquivo.fileno())
    with transacao(administrativo=True) as cursor:
        registrar(cursor, "backup.criado")
    return destino


def ler(arquivo):
    caminho = Path(arquivo)
    if caminho.stat().st_size > LIMITE * 2:
        raise ValueError("Arquivo maior que o limite aceito.")
    try:
        corpo = cofre().decrypt(caminho.read_bytes())
        if len(corpo) > LIMITE:
            raise ValueError("Conteúdo maior que o limite aceito.")
        dados = json.loads(corpo)
        if dados.get("formato") != 1 or set(dados.get("tabelas", {})) != set(TABELAS):
            raise ValueError("Formato de backup incompatível.")
        for tabela in TABELAS:
            item = dados["tabelas"][tabela]
            if not isinstance(item["colunas"], list) or not isinstance(item["linhas"], list):
                raise ValueError("Estrutura de backup inválida.")
            if any(
                not isinstance(linha, list)
                or len(linha) != len(item["colunas"])
                or any(isinstance(v, (list, dict)) for v in linha)
                for linha in item["linhas"]
            ):
                raise ValueError("Estrutura de backup inválida.")
        return dados
    except (InvalidToken, UnicodeError, json.JSONDecodeError, KeyError, TypeError, AttributeError):
        raise ValueError(
            "Backup inválido, alterado ou chave incorreta. Nenhum dado foi restaurado."
        ) from None


def restaurar(arquivo, destino):
    if not re.fullmatch(r"(?:test_)?restore_[a-zA-Z0-9_]{1,45}", destino) or destino == os.getenv("DB_NAME"):
        raise ValueError("Use um banco vazio separado com prefixo restore_ ou test_restore_.")
    dados = ler(arquivo)  # Autenticar completamente antes de abrir o destino.
    conexao = conectar(administrativo=True, banco=destino)
    try:
        cursor = conexao.cursor()
        try:
            cursor.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=%s", (destino,))
            if cursor.fetchone()[0]:
                raise ValueError("Destino contém tabelas. Restauração recusada, sem apagar registros.")
            # Esquema vem do código instalado, não de SQL fornecido pelo backup.
            for sql in (RAIZ / "banco.sql").read_text(encoding="utf-8").split(";"):
                if sql.strip():
                    cursor.execute(sql)
            conexao.commit()
            conexao.start_transaction()
            for tabela in TABELAS:
                item = dados["tabelas"][tabela]
                cursor.execute(f"SELECT * FROM {tabela} LIMIT 0")
                colunas = [c[0] for c in cursor.description]
                cursor.fetchall()
                if colunas != item["colunas"]:
                    raise ValueError("Backup incompatível com a versão atual do esquema.")
                nomes = ",".join(f"`{c}`" for c in colunas)
                marcas = ",".join(["%s"] * len(colunas))
                for inicio in range(0, len(item["linhas"]), 200):
                    cursor.executemany(
                        f"INSERT INTO {tabela} ({nomes}) VALUES ({marcas})",
                        item["linhas"][inicio : inicio + 200],
                    )
            # Sessões e limites de login nunca são restaurados.
            conexao.commit()
        except Exception:
            conexao.rollback()
            raise
        finally:
            cursor.close()
    finally:
        conexao.close()
    with transacao(administrativo=True) as cursor:
        registrar(cursor, "backup.restaurado_em_banco_separado")


def registrar_comandos(app):
    app.cli.add_command(criar_backup)
    app.cli.add_command(verificar_backup)
    app.cli.add_command(restaurar_backup)


@click.command("criar-backup")
@click.option(
    "--destino", type=click.Path(path_type=Path), required=True, help="Arquivo .enc fora da pasta do app."
)
def criar_backup(destino):
    """Cria backup cifrado com chave independente. Não sobrescreve arquivos."""
    try:
        arquivo = criar(destino)
    except (ValueError, OSError, mysql.connector.Error):
        raise click.ClickException(
            "Backup não confirmado. Confira chave, permissões, limite e diretório; preserve arquivos existentes."
        ) from None
    click.echo(f"Backup cifrado criado: {arquivo}")


@click.command("verificar-backup")
@click.argument("arquivo", type=click.Path(exists=True, path_type=Path))
def verificar_backup(arquivo):
    """Verifica autenticidade e formato sem imprimir dados de hóspedes."""
    try:
        dados = ler(arquivo)
    except (ValueError, OSError):
        raise click.ClickException("Backup inválido, incompatível ou chave indisponível.") from None
    click.echo(
        f"Backup válido; criado em UTC: {dados['criado_utc']}. A restauração real ainda precisa ser testada."
    )


@click.command("restaurar-backup")
@click.argument("arquivo", type=click.Path(exists=True, path_type=Path))
@click.option("--destino", required=True, help="Banco existente, vazio e separado: restore_...")
@click.option("--confirmar", is_flag=True, help="Confirma a importação no banco separado.")
def restaurar_backup(arquivo, destino, confirmar):
    """Restaura somente em banco separado vazio; nunca apaga o banco do hotel."""
    if not confirmar:
        raise click.ClickException("Confira o destino e informe --confirmar para importar no banco vazio.")
    try:
        restaurar(arquivo, destino)
    except (ValueError, OSError, mysql.connector.Error):
        raise click.ClickException(
            "Restauração não confirmada. Confira chave, destino vazio, versão e permissões. O banco do hotel foi preservado."
        ) from None
    click.echo("Backup restaurado no banco separado. Valide os dados antes de qualquer troca de ambiente.")
