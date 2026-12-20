"""Autenticação, sessões e políticas HTTP centralizadas para todas as rotas.

Segredos TOTP usam Fernet da biblioteca cryptography; não implementamos criptografia.
O banco é a autoridade das sessões, permitindo revogação imediata entre processos.
"""

import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timedelta, timezone

import click
import pyotp
from cryptography.fernet import Fernet
from flask import abort, current_app, flash, g, redirect, render_template, request, session, url_for
from werkzeug.exceptions import SecurityError
from werkzeug.security import check_password_hash, generate_password_hash

from auditoria import registrar
from banco import transacao
from confirmacao import detalhes
from politicas import ambiente, opcao, validar_senha
from relogio import agora

HASH_INEXISTENTE = generate_password_hash(secrets.token_urlsafe(32))


def exigir_admin():
    if not g.get("usuario") or g.usuario["perfil"] != "admin":
        with transacao() as cursor:
            registrar(cursor, "acesso.recusado")
        abort(403)


def cofre_mfa():
    chave = os.getenv("MFA_ENCRYPTION_KEY", "")
    if not chave:
        raise RuntimeError("Configure MFA_ENCRYPTION_KEY para habilitar autenticação em duas etapas.")
    return Fernet(chave.encode("ascii"))


def configurar(app):
    producao = ambiente() == "production"
    cookie_seguro = opcao("COOKIE_SECURE")
    exigir_mfa = opcao("REQUIRE_MFA", producao)
    exigir_admin_mfa = opcao("REQUIRE_ADMIN_MFA", producao)
    confiar_proxy = opcao("TRUST_PROXY")
    chave = os.getenv("SECRET_KEY", "")
    if len(chave) < 48 or chave.startswith("troque-"):
        raise RuntimeError("Configure SECRET_KEY aleatória com pelo menos 48 caracteres no .env.")
    hosts = [h.strip() for h in os.getenv("TRUSTED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
    if not hosts or "*" in hosts:
        raise RuntimeError("Defina TRUSTED_HOSTS com nomes explícitos.")
    if producao and (not cookie_seguro or not exigir_mfa or not exigir_admin_mfa):
        raise RuntimeError("Produção exige cookies seguros e MFA para todas as contas.")
    if producao and os.getenv("FLASK_DEBUG", "0").lower() not in ("0", "false", ""):
        raise RuntimeError("Depuração não é permitida em produção.")
    if producao and (
        not re.fullmatch(r"[a-zA-Z0-9_.-]{1,32}", os.getenv("DB_USER", ""))
        or os.getenv("DB_USER", "").lower() == "root"
        or not os.getenv("DB_PASSWORD")
    ):
        raise RuntimeError("Produção exige usuário MySQL dedicado e senha.")
    if producao:
        cofre_mfa()
    app.config.update(
        SECRET_KEY=chave,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=cookie_seguro,
        SESSION_COOKIE_NAME="hotel_session",
        SESSION_REFRESH_EACH_REQUEST=False,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        MAX_CONTENT_LENGTH=64 * 1024,
        MAX_FORM_MEMORY_SIZE=64 * 1024,
        MAX_FORM_PARTS=40,
        TRUSTED_HOSTS=hosts,
        PRODUCTION=producao,
        REQUIRE_ADMIN_MFA=exigir_admin_mfa,
        REQUIRE_MFA=exigir_mfa,
        TRUST_PROXY=confiar_proxy,
        SESSION_IDLE_SECONDS=30 * 60,
    )
    # O servidor Waitress valida o peer e normaliza os cabeçalhos uma única vez.
    # Não confiar diretamente em X-Forwarded-* recebido pelo Flask.
    app.before_request(proteger)
    app.after_request(cabecalhos)
    app.context_processor(contexto)
    app.add_url_rule("/login", "login", login, methods=["GET", "POST"])
    app.add_url_rule("/sair", "sair", sair, methods=["POST"])
    app.add_url_rule("/continuar-sessao", "continuar_sessao", continuar_sessao, methods=["POST"])
    app.cli.add_command(configurar_mfa)
    app.cli.add_command(redefinir_senha)
    app.cli.add_command(revogar_sessoes)
    app.cli.add_command(limpar_seguranca)
    app.cli.add_command(exportar_auditoria)


def proteger():
    g.usuario = None
    g.requisicao_id = secrets.token_hex(16)
    if isinstance(request.routing_exception, SecurityError):
        # Host inválido não possui URL adapter; não renderizar links com url_for.
        return "Endereço não autorizado.", 400
    if current_app.config["PRODUCTION"] and not request.is_secure:
        # Não reenviar corpo POST recebido por HTTP; HTTPS precisa existir no proxy.
        if request.method != "GET":
            abort(400)
        return redirect(request.url.replace("http://", "https://", 1), code=308)
    if request.endpoint == "static":
        return
    token = session.get("sessao_id")
    if token:
        with transacao() as cursor:
            cursor.execute(
                """SELECT u.id,u.login,u.perfil,s.expira_em,s.ultima_atividade FROM sessoes s
                JOIN usuarios u ON u.id=s.usuario_id WHERE s.id=%s AND u.ativo=1 FOR UPDATE""",
                (token,),
            )
            usuario = cursor.fetchone()
            momento = agora()
            precisa_mfa = current_app.config["REQUIRE_MFA"] or (
                usuario and usuario["perfil"] == "admin" and current_app.config["REQUIRE_ADMIN_MFA"]
            )
            mfa_da_sessao = not precisa_mfa or session.get("mfa_verificado") is True
            if (
                usuario
                and mfa_da_sessao
                and usuario["expira_em"] > momento
                and usuario["ultima_atividade"]
                > momento - timedelta(seconds=current_app.config["SESSION_IDLE_SECONDS"])
            ):
                g.usuario = usuario
                cursor.execute("UPDATE sessoes SET ultima_atividade=%s WHERE id=%s", (momento, token))
            else:
                cursor.execute("DELETE FROM sessoes WHERE id=%s", (token,))
                session.clear()
                flash("Seu acesso terminou por segurança. Entre novamente para continuar.", "error")
    if request.endpoint != "login" and not g.usuario:
        return redirect(url_for("login"))
    if request.method == "POST":
        recebido = request.form.get("csrf_token", "")
        esperado = session.get("csrf_token", "")
        if not esperado or not hmac.compare_digest(esperado.encode(), recebido.encode()):
            with transacao() as cursor:
                registrar(cursor, "csrf.recusado")
            abort(400)
        # Confirmação renderizada no servidor: funciona também sem JavaScript.
        rotulos = {
            "situacao": "Alterar a situação deste cadastro",
            "acao_reserva": "Atualizar esta hospedagem",
            "confirmar_pagamento": "Confirmar que este pagamento foi recebido",
            "pagamentos": "Registrar este pagamento",
        }
        if request.endpoint in rotulos and request.form.get("confirmacao") != "sim":
            if request.endpoint == "situacao":
                exigir_admin()
                if request.view_args["modulo"] not in ("clientes", "quartos", "funcionarios"):
                    abort(404)
                destino = url_for(request.view_args["modulo"])
            else:
                destino = url_for("reservas" if request.endpoint == "acao_reserva" else "pagamentos")
            if request.endpoint == "acao_reserva":
                rotulos["acao_reserva"] = {
                    "checkin": "Registrar a chegada do hóspede",
                    "checkout": "Registrar a saída e liberar o quarto",
                    "cancelar": "Cancelar esta reserva",
                }.get(request.view_args["acao"], "Atualizar hospedagem")
            return render_template(
                "confirmar.html",
                titulo="Confira antes de confirmar",
                acao=rotulos[request.endpoint],
                voltar=destino,
                detalhes=detalhes(request.endpoint, request.view_args or {}, request.form),
            )


def contexto():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return {
        "csrf_token": session["csrf_token"],
        "usuario": g.get("usuario"),
        "hoje": agora().date(),
        "novo_token": lambda: secrets.token_hex(32),
        "formulario": request.form if request.method == "POST" else {},
        "sessao_limite": current_app.config["SESSION_IDLE_SECONDS"],
    }


def cabecalhos(resposta):
    resposta.headers.update(
        {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "X-Request-ID": g.get("requisicao_id", ""),
            "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
            "Cross-Origin-Opener-Policy": "same-origin",
            "Content-Security-Policy": "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        }
    )
    if current_app.config["PRODUCTION"]:
        resposta.headers["Strict-Transport-Security"] = "max-age=31536000"
    if request.endpoint != "static":
        resposta.headers["Cache-Control"] = "no-store, private"
    return resposta


def login():
    if request.method == "GET" and g.usuario:
        return redirect(url_for("inicio"))
    if request.method == "POST":
        nome = request.form.get("login", "").strip().lower()[:60]
        senha = request.form.get("senha", "")[:129]
        # Contador compartilhado por IP (HMAC, sem guardar o endereço bruto).
        endereco = hmac.new(
            current_app.secret_key.encode(), (request.remote_addr or "").encode(), hashlib.sha256
        ).hexdigest()
        valido = False
        with transacao() as cursor:
            momento = agora()
            janela = momento.replace(minute=(momento.minute // 15) * 15, second=0, microsecond=0)
            cursor.execute(
                """INSERT INTO limites_login (origem,janela,tentativas) VALUES (%s,%s,1)
                ON DUPLICATE KEY UPDATE tentativas=tentativas+1""",
                (endereco, janela),
            )
            cursor.execute(
                "SELECT tentativas FROM limites_login WHERE origem=%s AND janela=%s FOR UPDATE",
                (endereco, janela),
            )
            limitado = cursor.fetchone()["tentativas"] > 40
            if limitado:
                registrar(cursor, "login.limite_origem")
            else:
                cursor.execute("SELECT * FROM usuarios WHERE login=%s FOR UPDATE", (nome,))
                usuario = cursor.fetchone()
                senha_correta = check_password_hash(
                    usuario["senha_hash"] if usuario else HASH_INEXISTENTE, senha
                )
                if usuario and usuario["ativo"]:
                    bloqueado = usuario["bloqueado_ate"] and usuario["bloqueado_ate"] > momento
                    cursor.execute(
                        "SELECT * FROM usuario_mfa WHERE usuario_id=%s FOR UPDATE", (usuario["id"],)
                    )
                    mfa = cursor.fetchone()
                    mfa_correto = (
                        not mfa
                        and not current_app.config["REQUIRE_MFA"]
                        and not (usuario["perfil"] == "admin" and current_app.config["REQUIRE_ADMIN_MFA"])
                    )
                    passo = None
                    if mfa and senha_correta and not bloqueado:
                        otp = pyotp.TOTP(cofre_mfa().decrypt(mfa["segredo"].encode()).decode())
                        instante = datetime.now(timezone.utc)
                        passo = otp.timecode(instante)
                        codigo = request.form.get("codigo", "")
                        mfa_correto = bool(
                            re.fullmatch(r"[0-9]{6}", codigo)
                            and otp.verify(codigo, for_time=instante)
                            and passo > mfa["ultimo_passo"]
                        )
                    if not bloqueado and senha_correta and mfa_correto:
                        valido = True
                        cursor.execute(
                            "UPDATE usuarios SET tentativas=0,bloqueado_ate=NULL WHERE id=%s",
                            (usuario["id"],),
                        )
                        if mfa:
                            cursor.execute(
                                "UPDATE usuario_mfa SET ultimo_passo=%s WHERE usuario_id=%s",
                                (passo, usuario["id"]),
                            )
                        session.clear()
                        session["sessao_id"] = secrets.token_hex(32)
                        # Marcador assinado invalida sessões anteriores à exigência de MFA.
                        session["mfa_verificado"] = bool(mfa)
                        session.permanent = True
                        cursor.execute(
                            "INSERT INTO sessoes (id,usuario_id,expira_em,ultima_atividade) VALUES (%s,%s,%s,%s)",
                            (session["sessao_id"], usuario["id"], momento + timedelta(hours=8), momento),
                        )
                        registrar(cursor, "login.sucesso", usuario_id=usuario["id"])
                    elif not bloqueado:
                        tentativas = usuario["tentativas"] + 1
                        ate = momento + timedelta(minutes=15) if tentativas >= 5 else None
                        cursor.execute(
                            "UPDATE usuarios SET tentativas=%s,bloqueado_ate=%s WHERE id=%s",
                            (0 if ate else tentativas, ate, usuario["id"]),
                        )
                if not valido:
                    registrar(cursor, "login.recusado", usuario_id=usuario["id"] if usuario else None)
        if valido:
            return redirect(url_for("inicio"))
        flash(
            "Usuário, senha ou código inválidos, ou acesso temporariamente bloqueado. Confira seus dados e tente novamente em 15 minutos se necessário.",
            "error",
        )
    return render_template("login.html", titulo="Entrar")


def sair():
    with transacao() as cursor:
        cursor.execute("DELETE FROM sessoes WHERE id=%s", (session.get("sessao_id"),))
        registrar(cursor, "logout")
    session.clear()
    return redirect(url_for("login"))


def continuar_sessao():
    flash("Você pode continuar usando o sistema.")
    return redirect(url_for("inicio"))


@click.command("configurar-mfa")
@click.argument("login")
def configurar_mfa(login):
    """Ativa ou substitui MFA após comprovar um código. Use um terminal privado."""
    segredo = pyotp.random_base32()
    otp = pyotp.TOTP(segredo)
    cifrado = cofre_mfa().encrypt(segredo.encode()).decode()
    click.echo("No aplicativo autenticador, cadastre esta chave (não compartilhe): " + segredo)
    click.echo(otp.provisioning_uri(name=login, issuer_name="Hotel Barbosa"))
    codigo = click.prompt("Código de seis dígitos exibido pelo aplicativo", hide_input=True)
    if not otp.verify(codigo):
        raise click.ClickException("Código inválido. Nenhuma alteração realizada.")
    with transacao(administrativo=True) as cursor:
        cursor.execute(
            "SELECT id FROM usuarios WHERE login=%s AND ativo=1 FOR UPDATE", (login.strip().lower(),)
        )
        usuario = cursor.fetchone()
        if not usuario:
            raise click.ClickException("Usuário ativo não encontrado.")
        cursor.execute(
            """INSERT INTO usuario_mfa (usuario_id,segredo,ultimo_passo) VALUES (%s,%s,%s)
            ON DUPLICATE KEY UPDATE segredo=VALUES(segredo),ultimo_passo=VALUES(ultimo_passo)""",
            (usuario["id"], cifrado, otp.timecode(datetime.now(timezone.utc))),
        )
        cursor.execute("DELETE FROM sessoes WHERE usuario_id=%s", (usuario["id"],))
        registrar(cursor, "mfa.configurado", "usuarios", usuario["id"])
    click.echo("Duas etapas ativadas. Entre com um novo código. Sessões anteriores revogadas.")


@click.command("redefinir-senha")
@click.argument("login")
@click.password_option(confirmation_prompt=True)
def redefinir_senha(login, password):
    """Recuperação administrativa local; não revela nem envia a senha anterior."""
    validar_senha(password, login)
    with transacao(administrativo=True) as cursor:
        cursor.execute("SELECT id FROM usuarios WHERE login=%s FOR UPDATE", (login.strip().lower(),))
        usuario = cursor.fetchone()
        if not usuario:
            raise click.ClickException("Usuário não encontrado.")
        cursor.execute(
            "UPDATE usuarios SET senha_hash=%s,tentativas=0,bloqueado_ate=NULL WHERE id=%s",
            (generate_password_hash(password), usuario["id"]),
        )
        cursor.execute("DELETE FROM sessoes WHERE usuario_id=%s", (usuario["id"],))
        registrar(cursor, "senha.redefinida", "usuarios", usuario["id"])
    click.echo("Senha alterada e sessões revogadas. O MFA foi preservado.")


@click.command("revogar-sessoes")
@click.argument("login")
def revogar_sessoes(login):
    """Encerra todos os acessos de uma conta sem alterar sua senha."""
    with transacao(administrativo=True) as cursor:
        cursor.execute("SELECT id FROM usuarios WHERE login=%s FOR UPDATE", (login.strip().lower(),))
        usuario = cursor.fetchone()
        if usuario:
            cursor.execute("DELETE FROM sessoes WHERE usuario_id=%s", (usuario["id"],))
            registrar(cursor, "sessoes.revogadas", "usuarios", usuario["id"])
    click.echo("Sessões revogadas, se existentes.")


@click.command("limpar-seguranca")
def limpar_seguranca():
    """Remova contadores antigos e sessões expiradas diariamente; preserve auditoria."""
    with transacao() as cursor:
        cursor.execute(
            "DELETE FROM sessoes WHERE expira_em < %s OR ultima_atividade < %s",
            (agora(), agora() - timedelta(minutes=30)),
        )
        cursor.execute("DELETE FROM limites_login WHERE janela < %s", (agora() - timedelta(days=1),))
    click.echo("Sessões expiradas e contadores antigos removidos. Auditoria preservada.")


@click.command("exportar-auditoria")
@click.option("--depois-id", type=click.IntRange(min=0), default=0)
@click.option("--limite", type=click.IntRange(min=1, max=10000), default=1000)
def exportar_auditoria(depois_id, limite):
    """Exporta JSONL para coletor protegido; não inclui senhas, CPF nem corpo de requisições."""
    import json

    with transacao(administrativo=True) as cursor:
        cursor.execute(
            """SELECT a.*,c.requisicao_id,c.operador FROM auditoria a
            LEFT JOIN auditoria_contexto c ON c.auditoria_id=a.id
            WHERE a.id > %s ORDER BY a.id LIMIT %s""",
            (depois_id, limite),
        )
        eventos = cursor.fetchall()
    for evento in eventos:
        click.echo(json.dumps(evento, default=str, ensure_ascii=False))
