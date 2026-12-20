"""Integração com MySQL real. Use somente um DB_NAME iniciado por test_."""

import os
import secrets
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from html.parser import HTMLParser
from threading import Barrier
from unittest.mock import patch

if not os.getenv("DB_NAME", "").startswith("test_"):
    raise RuntimeError("Testes precisam de banco descartável com nome iniciado por test_.")

from app import app
from banco import consultar, executar, transacao
from reserva import Reserva, agora
from validacao import cpf_valido, dinheiro


class Formularios(HTMLParser):
    def __init__(self):
        super().__init__()
        self.formularios = []
        self.atual = None
        self.links = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form":
            self.atual = {"metodo": attrs.get("method", "get"), "csrf": False}
            self.formularios.append(self.atual)
        if tag == "input" and attrs.get("name") == "csrf_token" and self.atual:
            self.atual["csrf"] = bool(attrs.get("value"))
        if tag in ("a", "link"):
            self.links.add(attrs.get("href", ""))

    def handle_endtag(self, tag):
        if tag == "form":
            self.atual = None


class SistemaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config.update(TESTING=True)
        resultado = app.test_cli_runner().invoke(args=["iniciar-banco"])
        if resultado.exit_code:
            raise RuntimeError(resultado.output) from resultado.exception

    def setUp(self):
        with transacao() as cursor:
            for tabela in (
                "sessoes",
                "limites_login",
                "usuario_mfa",
                "auditoria_contexto",
                "auditoria",
                "operacoes",
                "pagamentos",
                "reservas",
                "usuarios",
                "funcionarios",
                "quartos",
                "clientes",
            ):
                cursor.execute("DELETE FROM " + tabela)
        self.senha = "Senha-ficticia-para-teste-123!"
        for login, perfil in [("admin", "admin"), ("recepcao", "recepcao")]:
            resultado = app.test_cli_runner().invoke(
                args=["criar-usuario", "--login", login, "--perfil", perfil, "--password", self.senha]
            )
            self.assertEqual(resultado.exit_code, 0, resultado.output)
        self.client = app.test_client()
        self.entrar()

    def token(self, client=None):
        client = client or self.client
        with client.session_transaction() as sessao:
            return sessao["csrf_token"]

    def entrar(self, nome="admin", client=None):
        client = client or self.client
        self.assertEqual(client.get("/login").status_code, 200)
        resposta = client.post(
            "/login",
            data={"login": nome, "senha": self.senha, "csrf_token": self.token(client)},
            follow_redirects=True,
        )
        self.assertEqual(resposta.status_code, 200)
        return resposta

    def postar(self, url, valores=None, client=None):
        client = client or self.client
        valores = dict(valores or {})
        valores["csrf_token"] = self.token(client)
        valores.setdefault("operacao_token", secrets.token_hex(32))
        valores.setdefault("confirmacao", "sim")
        return client.post(url, data=valores, follow_redirects=True)

    def cadastrar(self):
        self.assertIn(
            "salvo",
            self.postar(
                "/clientes",
                {
                    "nome": "Hóspede Fictício",
                    "cpf": "529.982.247-25",
                    "telefone": "(11) 99999-9999",
                    "email": "teste@example.invalid",
                    "nascimento": "1990-05-01",
                },
            ).get_data(as_text=True),
        )
        self.assertIn(
            "salvo",
            self.postar(
                "/quartos",
                {
                    "numero": "101",
                    "tipo": "Casal",
                    "valor_diaria": "150.50",
                    "valor_mensal": "3000",
                    "capacidade": "2",
                    "banheiro": "on",
                },
            ).get_data(as_text=True),
        )
        self.postar(
            "/funcionarios",
            {
                "nome": "Funcionário Fictício",
                "cpf": "11144477735",
                "telefone": "11988888888",
                "cargo": "Recepcionista",
            },
        )
        cliente = consultar("SELECT id FROM clientes")[0]["id"]
        quarto = consultar("SELECT id FROM quartos")[0]["id"]
        funcionario = consultar("SELECT id FROM funcionarios")[0]["id"]
        return cliente, quarto, funcionario

    def reservar(self, cliente, quarto, funcionario=None, dias=2):
        hoje = agora().date()
        resposta = self.postar(
            "/reservas",
            {
                "cliente_id": cliente,
                "quarto_id": quarto,
                "funcionario_id": funcionario or "",
                "entrada": hoje.isoformat(),
                "saida": (hoje + timedelta(days=dias)).isoformat(),
            },
        )
        self.assertEqual(resposta.status_code, 200)
        return consultar("SELECT * FROM reservas ORDER BY id DESC")[0]

    def test_rotas_navegacao_css_e_csrf_dos_formularios(self):
        urls = ["/", "/clientes", "/quartos", "/funcionarios", "/reservas", "/pagamentos", "/relatorios"]
        for url in urls:
            with self.subTest(url=url):
                resposta = self.client.get(url)
                self.assertEqual(resposta.status_code, 200)
                parser = Formularios()
                parser.feed(resposta.get_data(as_text=True))
                for form in parser.formularios:
                    if form["metodo"].lower() == "post":
                        self.assertTrue(form["csrf"])
                for link in parser.links:
                    if link.startswith("/"):
                        with self.client.get(link) as resposta_link:
                            self.assertEqual(resposta_link.status_code, 200, link)
                self.assertIn("default-src 'self'", resposta.headers["Content-Security-Policy"])
        self.assertEqual(self.client.get("/inexistente").status_code, 404)
        with self.client.get("/static/style.css") as resposta_css:
            self.assertEqual(resposta_css.status_code, 200)

    def test_login_csrf_logout_e_permissoes(self):
        anonimo = app.test_client()
        for url in ["/", "/clientes", "/quartos", "/reservas", "/pagamentos", "/relatorios", "/funcionarios"]:
            self.assertEqual(anonimo.get(url).status_code, 302)
        self.assertEqual(self.client.post("/clientes", data={"nome": "x"}).status_code, 400)
        self.assertEqual(self.client.post("/clientes", data={"csrf_token": "á"}).status_code, 400)
        recepcao = app.test_client()
        self.entrar("recepcao", recepcao)
        for url in ["/funcionarios", "/relatorios"]:
            self.assertEqual(recepcao.get(url).status_code, 403)
        for url in ["/funcionarios", "/quartos", "/cadastros/clientes/1/situacao"]:
            self.assertEqual(self.postar(url, client=recepcao).status_code, 403)
        self.assertEqual(self.postar("/sair").status_code, 200)
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_bloqueio_login_hash_e_revogacao(self):
        self.postar("/sair")
        self.client.get("/login")
        for _ in range(5):
            self.postar("/login", {"login": "admin", "senha": "errada"})
        self.assertIn(
            "bloqueado", self.postar("/login", {"login": "admin", "senha": self.senha}).get_data(as_text=True)
        )
        usuario = consultar("SELECT * FROM usuarios WHERE login='admin'")[0]
        self.assertNotEqual(usuario["senha_hash"], self.senha)
        self.assertIsNotNone(usuario["bloqueado_ate"])
        executar("UPDATE usuarios SET bloqueado_ate=NULL WHERE id=%s", (usuario["id"],))
        self.entrar()
        resultado = app.test_cli_runner().invoke(args=["desativar-usuario", "admin"])
        self.assertEqual(resultado.exit_code, 0)
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_cadastros_consulta_edicao_desativacao_reativacao(self):
        cliente, quarto, funcionario = self.cadastrar()
        self.assertIn(
            "Hóspede Fictício", self.client.get("/clientes?busca=52998224725").get_data(as_text=True)
        )
        self.assertIn("101", self.client.get("/quartos?busca=101").get_data(as_text=True))
        self.assertIn(
            "Funcionário Fictício", self.client.get("/funcionarios?busca=Fict").get_data(as_text=True)
        )
        for modulo, codigo in [("clientes", cliente), ("quartos", quarto), ("funcionarios", funcionario)]:
            self.assertEqual(self.client.get(f"/{modulo}?editar={codigo}").status_code, 200)
        self.postar(
            "/clientes",
            {"id": cliente, "nome": "Nome Editado", "cpf": "52998224725", "telefone": "11999999999"},
        )
        self.postar(
            "/quartos",
            {"id": quarto, "numero": "102", "tipo": "Suite", "valor_diaria": "200", "capacidade": "3"},
        )
        self.postar(
            "/funcionarios",
            {
                "id": funcionario,
                "nome": "Equipe Editada",
                "cpf": "11144477735",
                "telefone": "11988888888",
                "cargo": "Gerente",
            },
        )
        self.assertEqual(consultar("SELECT nome FROM clientes")[0]["nome"], "Nome Editado")
        self.assertEqual(consultar("SELECT numero FROM quartos")[0]["numero"], 102)
        self.assertEqual(consultar("SELECT cargo FROM funcionarios")[0]["cargo"], "Gerente")
        for modulo, codigo in [("clientes", cliente), ("quartos", quarto), ("funcionarios", funcionario)]:
            self.postar(f"/cadastros/{modulo}/{codigo}/situacao")
            self.assertEqual(consultar("SELECT ativo FROM " + modulo)[0]["ativo"], 0)
            self.postar(f"/cadastros/{modulo}/{codigo}/situacao")
            self.assertEqual(consultar("SELECT ativo FROM " + modulo)[0]["ativo"], 1)

    def test_duplicados_e_validacao_dados(self):
        self.cadastrar()
        resposta = self.postar(
            "/clientes", {"nome": "Duplicado", "cpf": "52998224725", "telefone": "11999999999"}
        )
        self.assertIn("CPF já cadastrado", resposta.get_data(as_text=True))
        resposta = self.postar(
            "/quartos", {"numero": "101", "tipo": "Casal", "valor_diaria": "100", "capacidade": "2"}
        )
        self.assertIn("já cadastrado", resposta.get_data(as_text=True))
        resposta = self.postar(
            "/funcionarios",
            {"nome": "Duplicado", "cpf": "11144477735", "telefone": "11988888888", "cargo": "Gerente"},
        )
        self.assertIn("CPF já cadastrado", resposta.get_data(as_text=True))
        for valores in [
            {"cpf": "00000000000"},
            {"cpf": "12345678901"},
            {"telefone": "abc"},
            {"nascimento": "2999-01-01"},
            {"email": "invalido"},
        ]:
            cadastro = {"nome": "Teste", "cpf": "12345678909", "telefone": "11999999999"}
            cadastro.update(valores)
            self.postar("/clientes", cadastro)
        self.assertEqual(len(consultar("SELECT id FROM clientes")), 1)
        for valor in ["NaN", "Infinity", "-1", "1.001", "0", "999999999999999999999"]:
            with self.assertRaises(ValueError):
                dinheiro(valor)
        self.assertEqual(cpf_valido("529.982.247-25"), "52998224725")
        self.assertEqual(self.client.get("/clientes?editar=abc").status_code, 404)

    def test_reserva_conflito_disponibilidade_e_diaria_preservada(self):
        cliente, quarto, funcionario = self.cadastrar()
        r = self.reservar(cliente, quarto, funcionario)
        self.assertEqual(r["total"], Decimal("301.00"))
        self.reservar(cliente, quarto, funcionario)
        self.assertEqual(len(consultar("SELECT id FROM reservas")), 1)
        hoje = agora().date()
        resposta = self.client.get(f"/reservas?entrada={hoje}&saida={hoje + timedelta(days=2)}")
        self.assertNotIn(f'<option value="{quarto}">Quarto', resposta.get_data(as_text=True))
        seguinte = Reserva(cliente, quarto, hoje + timedelta(days=2), hoje + timedelta(days=3))
        seguinte.salvar()
        executar("UPDATE quartos SET valor_diaria=999 WHERE id=%s", (quarto,))
        self.assertEqual(
            consultar("SELECT total FROM reservas WHERE id=%s", (r["id"],))[0]["total"], Decimal("301.00")
        )
        for modulo, codigo in [("clientes", cliente), ("quartos", quarto), ("funcionarios", funcionario)]:
            self.assertIn(
                "reservas ativas",
                self.postar(f"/cadastros/{modulo}/{codigo}/situacao").get_data(as_text=True),
            )
            self.assertEqual(
                consultar("SELECT ativo FROM " + modulo + " WHERE id=%s", (codigo,))[0]["ativo"], 1
            )

    def test_checkin_checkout_dashboard_historico(self):
        cliente, quarto, _ = self.cadastrar()
        r = self.reservar(cliente, quarto)
        self.postar(f"/reservas/{r['id']}/checkout")
        self.assertEqual(consultar("SELECT status FROM reservas")[0]["status"], "reservada")
        self.postar(f"/reservas/{r['id']}/checkin")
        self.assertEqual(consultar("SELECT status FROM quartos")[0]["status"], "ocupado")
        self.assertEqual(consultar("SELECT status FROM reservas")[0]["status"], "hospedada")
        self.assertIn("Quartos ocupados", self.client.get("/").get_data(as_text=True))
        self.postar(f"/reservas/{r['id']}/cancelar")
        self.assertEqual(consultar("SELECT status FROM reservas")[0]["status"], "hospedada")
        self.postar(f"/reservas/{r['id']}/checkout")
        self.assertEqual(consultar("SELECT status FROM quartos")[0]["status"], "desocupado")
        self.assertIsNotNone(consultar("SELECT checkout_em FROM reservas")[0]["checkout_em"])
        for modulo, codigo in [("clientes", cliente), ("quartos", quarto)]:
            self.postar(f"/cadastros/{modulo}/{codigo}/situacao")
        self.assertEqual(len(consultar("SELECT id FROM reservas")), 1)
        self.assertIn("Hóspede Fictício", self.client.get("/reservas").get_data(as_text=True))

    def test_cancelamento_datas_e_inativos(self):
        cliente, quarto, _ = self.cadastrar()
        hoje = agora().date()
        for entrada, saida in [
            (hoje, hoje),
            (hoje - timedelta(days=1), hoje),
            (hoje + timedelta(days=2), hoje),
        ]:
            with self.assertRaises(ValueError):
                Reserva(cliente, quarto, entrada, saida).salvar()
        r = Reserva(cliente, quarto, hoje + timedelta(days=3), hoje + timedelta(days=4)).salvar()
        self.postar(f"/reservas/{r}/checkin")
        self.assertEqual(consultar("SELECT status FROM reservas")[0]["status"], "reservada")
        self.postar(f"/reservas/{r}/cancelar")
        self.assertEqual(consultar("SELECT status FROM reservas")[0]["status"], "cancelada")
        self.postar(f"/cadastros/clientes/{cliente}/situacao")
        with self.assertRaises(ValueError):
            Reserva(cliente, quarto, hoje, hoje + timedelta(days=1)).salvar()

    def test_pagamentos_confirmacao_relatorio_csv(self):
        cliente, quarto, _ = self.cadastrar()
        r = self.reservar(cliente, quarto)
        self.postar(
            "/pagamentos", {"reserva_id": r["id"], "valor": "100.50", "forma": "PIX", "status": "Pendente"}
        )
        p = consultar("SELECT * FROM pagamentos")[0]
        self.assertIsNone(p["recebido_em"])
        self.postar(f"/reservas/{r['id']}/cancelar")
        self.assertEqual(consultar("SELECT status FROM reservas")[0]["status"], "reservada")
        self.postar("/pagamentos", {"reserva_id": r["id"], "valor": "999", "forma": "PIX", "status": "Pago"})
        self.assertEqual(len(consultar("SELECT id FROM pagamentos")), 1)
        self.postar(f"/pagamentos/{p['id']}/confirmar")
        p = consultar("SELECT * FROM pagamentos")[0]
        self.assertEqual(p["status"], "Pago")
        self.assertIsNotNone(p["recebido_em"])
        self.postar(f"/pagamentos/{p['id']}/confirmar")
        self.assertEqual(consultar("SELECT recebido_em FROM pagamentos")[0]["recebido_em"], p["recebido_em"])
        self.postar(
            "/pagamentos", {"reserva_id": r["id"], "valor": "200.50", "forma": "Dinheiro", "status": "Pago"}
        )
        self.assertIn("301,00", self.client.get("/relatorios").get_data(as_text=True))
        self.assertIn("text/csv", self.client.get("/relatorios?formato=csv").content_type)
        self.assertIn("100.50", self.client.get("/relatorios?formato=csv").get_data(as_text=True))

    def test_reservas_simultaneas(self):
        cliente, quarto, _ = self.cadastrar()
        outro = executar(
            "INSERT INTO clientes (nome,cpf,telefone) VALUES (%s,%s,%s)",
            ("Outro fictício", "12345678909", "11999999999"),
        )
        barreira = Barrier(2)

        def tentar(codigo):
            barreira.wait(timeout=10)
            try:
                Reserva(codigo, quarto, agora().date(), agora().date() + timedelta(days=2)).salvar()
                return "criada"
            except ValueError:
                return "conflito"

        with ThreadPoolExecutor(max_workers=2) as pool:
            resultados = list(pool.map(tentar, [cliente, outro]))
        self.assertCountEqual(resultados, ["criada", "conflito"])
        self.assertEqual(len(consultar("SELECT id FROM reservas")), 1)

    def test_sql_injection_e_html_escapado(self):
        cliente, quarto, _ = self.cadastrar()
        self.assertEqual(self.client.get("/clientes?busca=' OR 1=1 --").status_code, 200)
        self.assertEqual(len(consultar("SELECT id FROM clientes")), 1)
        self.postar(
            "/clientes",
            {
                "id": cliente,
                "nome": "<script>alert(1)</script>",
                "cpf": "52998224725",
                "telefone": "11999999999",
            },
        )
        html = self.client.get("/clientes").get_data(as_text=True)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>alert(1)</script>", html)

    def test_admin_inicial_idempotente_sem_senha_no_codigo(self):
        runner = app.test_cli_runner()
        with patch.dict(os.environ, {"ADMIN_INITIAL_LOGIN": "inicial", "ADMIN_INITIAL_PASSWORD": ""}):
            self.assertNotEqual(runner.invoke(args=["criar-admin"]).exit_code, 0)
        with patch.dict(os.environ, {"ADMIN_INITIAL_LOGIN": "inicial", "ADMIN_INITIAL_PASSWORD": self.senha}):
            self.assertEqual(runner.invoke(args=["criar-admin"]).exit_code, 0)
        usuario = consultar("SELECT * FROM usuarios WHERE login='inicial'")[0]
        self.assertEqual(usuario["perfil"], "admin")
        self.assertNotEqual(usuario["senha_hash"], self.senha)
        self.entrar("inicial", app.test_client())
        with patch.dict(
            os.environ, {"ADMIN_INITIAL_LOGIN": "inicial", "ADMIN_INITIAL_PASSWORD": "OutraSenhaFicticia123!"}
        ):
            resultado = runner.invoke(args=["criar-admin"])
        self.assertIn("preservados", resultado.output)
        self.assertEqual(
            consultar("SELECT senha_hash FROM usuarios WHERE id=%s", (usuario["id"],))[0]["senha_hash"],
            usuario["senha_hash"],
        )
        with patch.dict(
            os.environ, {"ADMIN_INITIAL_LOGIN": "recepcao", "ADMIN_INITIAL_PASSWORD": self.senha}
        ):
            runner.invoke(args=["criar-admin"])
        self.assertEqual(
            consultar("SELECT perfil FROM usuarios WHERE login='recepcao'")[0]["perfil"], "recepcao"
        )

    def test_dashboard_modelo_html_e_ocupacao_real(self):
        cliente, quarto, _ = self.cadastrar()
        r = self.reservar(cliente, quarto)
        html = self.client.get("/").get_data(as_text=True)
        self.assertEqual(html.count('<article class="stat">'), 4)
        self.assertRegex(html, r'id="hospedagens-ativas">0<')
        self.assertRegex(html, r'id="quartos-livres">1<')
        self.assertIn("Banco conectado", html)
        self.postar(f"/reservas/{r['id']}/checkin")
        html = self.client.get("/").get_data(as_text=True)
        self.assertRegex(html, r'id="hospedagens-ativas">1<')
        self.assertRegex(html, r'id="quartos-livres">0<')

    def test_relatorios_mensal_anual_personalizado_e_grafico(self):
        cliente, quarto, _ = self.cadastrar()
        r = self.reservar(cliente, quarto)
        self.postar(
            "/pagamentos", {"reserva_id": r["id"], "valor": "100.50", "forma": "PIX", "status": "Pago"}
        )
        self.postar(
            "/pagamentos", {"reserva_id": r["id"], "valor": "50", "forma": "PIX", "status": "Pendente"}
        )
        executar("UPDATE pagamentos SET recebido_em='2024-02-29 12:00:00' WHERE status='Pago'")
        mensal = self.client.get("/relatorios?tipo=mes&ano=2024&mes=2").get_data(as_text=True)
        self.assertIn("29/02/2024", mensal)
        self.assertIn("R$ 100,50", mensal)
        self.assertIn("R$ 50,00", mensal)
        self.assertEqual(mensal.count("<progress "), 1)
        anual = self.client.get("/relatorios?tipo=ano&ano=2024").get_data(as_text=True)
        self.assertEqual(anual.count("<progress "), 12)
        self.assertIn("31/12/2024", anual)
        self.assertIn("imprimir-relatorio", anual)
        outro_mes = self.client.get("/relatorios?tipo=mes&ano=2024&mes=3").get_data(as_text=True)
        self.assertNotIn("R$ 100,50", outro_mes)
        self.assertIn("R$ 50,00", outro_mes)
        personalizado = self.client.get(
            "/relatorios?tipo=personalizado&inicio=2024-02-29&fim=2024-02-29"
        ).get_data(as_text=True)
        self.assertIn("R$ 100,50", personalizado)
        self.assertEqual(
            self.client.get("/relatorios?tipo=ano&ano=0", follow_redirects=True).status_code, 200
        )
        self.assertEqual(
            self.client.get("/relatorios?tipo=personalizado&inicio=9999-12-01&fim=9999-12-30").status_code,
            200,
        )
        with self.client.get("/static/interface.js") as resposta_js:
            self.assertEqual(resposta_js.status_code, 200)

    def test_pagamento_reenvio_auditoria_e_dados_preservados(self):
        cliente, quarto, _ = self.cadastrar()
        r = self.reservar(cliente, quarto)
        token = secrets.token_hex(32)
        valores = {
            "reserva_id": r["id"],
            "valor": "50",
            "forma": "PIX",
            "status": "Pago",
            "operacao_token": token,
        }
        self.postar("/pagamentos", valores)
        self.postar("/pagamentos", valores)
        self.assertEqual(len(consultar("SELECT id FROM pagamentos")), 1)
        self.assertEqual(len(consultar("SELECT id FROM auditoria WHERE evento='pagamento.registrado'")), 1)
        html = self.postar(
            "/clientes", {"nome": "Nome preservado", "cpf": "invalido", "telefone": "11999999999"}
        ).get_data(as_text=True)
        self.assertIn('value="Nome preservado"', html)
        self.assertIn('role="alert"', html)

    def test_confirmacao_sem_javascript_nao_altera_dados(self):
        cliente, quarto, _ = self.cadastrar()
        r = self.reservar(cliente, quarto)
        valores = {
            "reserva_id": r["id"],
            "valor": "25",
            "forma": "PIX",
            "status": "Pago",
            "operacao_token": secrets.token_hex(32),
            "csrf_token": self.token(),
        }
        resposta = self.client.post("/pagamentos", data=valores)
        self.assertIn("Confira antes de confirmar", resposta.get_data(as_text=True))
        self.assertFalse(consultar("SELECT id FROM pagamentos"))
        valores["confirmacao"] = "sim"
        self.client.post("/pagamentos", data=valores)
        self.assertEqual(len(consultar("SELECT id FROM pagamentos")), 1)
        resposta = self.client.post(
            f"/cadastros/clientes/{cliente}/situacao", data={"csrf_token": self.token()}
        )
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(consultar("SELECT ativo FROM clientes")[0]["ativo"], 1)

    def test_sessao_inativa_absoluta_e_senha_revogam_acesso(self):
        executar("UPDATE sessoes SET ultima_atividade=%s", (agora() - timedelta(minutes=31),))
        self.assertEqual(self.client.get("/").status_code, 302)
        self.entrar()
        executar("UPDATE sessoes SET expira_em=%s", (agora() - timedelta(seconds=1),))
        self.assertEqual(self.client.get("/").status_code, 302)
        self.entrar()
        resultado = app.test_cli_runner().invoke(
            args=["redefinir-senha", "admin", "--password", "Outra-senha-ficticia-123!"]
        )
        self.assertEqual(resultado.exit_code, 0, resultado.output)
        self.assertEqual(self.client.get("/").status_code, 302)
        self.assertFalse(consultar("SELECT id FROM sessoes"))

    def test_mfa_cifrado_codigo_obrigatorio_e_nao_reutilizavel(self):
        import pyotp

        from seguranca import cofre_mfa

        segredo = pyotp.random_base32()
        usuario = consultar("SELECT id FROM usuarios WHERE login='admin'")[0]
        executar(
            "INSERT INTO usuario_mfa (usuario_id,segredo) VALUES (%s,%s)",
            (usuario["id"], cofre_mfa().encrypt(segredo.encode()).decode()),
        )
        self.postar("/sair")
        self.postar("/login", {"login": "admin", "senha": self.senha})
        self.assertEqual(self.client.get("/").status_code, 302)
        codigo = pyotp.TOTP(segredo).now()
        self.postar("/login", {"login": "admin", "senha": self.senha, "codigo": codigo})
        self.assertEqual(self.client.get("/").status_code, 200)
        self.postar("/sair")
        self.postar("/login", {"login": "admin", "senha": self.senha, "codigo": codigo})
        self.assertEqual(self.client.get("/").status_code, 302)
        self.assertNotIn(segredo, str(consultar("SELECT * FROM usuario_mfa")))

    def test_limite_origem_host_e_headers(self):
        self.assertEqual(self.client.get("/", headers={"Host": "outro.example.invalid"}).status_code, 400)
        resposta = self.client.get("/")
        self.assertIn("no-store", resposta.headers["Cache-Control"])
        self.assertIn("object-src 'none'", resposta.headers["Content-Security-Policy"])
        self.assertEqual(resposta.headers["Referrer-Policy"], "no-referrer")
        executar("UPDATE limites_login SET tentativas=41")
        self.postar("/sair")
        self.postar("/login", {"login": "admin", "senha": self.senha})
        self.assertEqual(self.client.get("/").status_code, 302)
        self.assertTrue(consultar("SELECT id FROM auditoria WHERE evento='login.limite_origem'"))

    def test_producao_exige_controles_e_https(self):
        from flask import Flask

        from seguranca import configurar

        with patch.dict(os.environ, {"APP_ENV": "production", "COOKIE_SECURE": "0"}):
            with self.assertRaises(RuntimeError):
                configurar(Flask("recusa"))
        with patch.dict(
            os.environ,
            {"APP_ENV": "production", "COOKIE_SECURE": "1", "REQUIRE_ADMIN_MFA": "1", "REQUIRE_MFA": "1"},
        ):
            producao = Flask("producao", template_folder=app.template_folder, root_path=app.root_path)
            configurar(producao)
            with producao.test_request_context("/login", base_url="https://localhost"):
                self.assertTrue(producao.config["SESSION_COOKIE_SECURE"])
            resposta = producao.test_client().get("/login", base_url="http://localhost")
            self.assertEqual(resposta.status_code, 308)
            self.assertIn("max-age=31536000", resposta.headers["Strict-Transport-Security"])

    def test_paginacao_e_reenvio_situacao_e_edicao_invalida(self):
        cliente, _, _ = self.cadastrar()
        token = secrets.token_hex(32)
        self.postar(f"/cadastros/clientes/{cliente}/situacao", {"operacao_token": token})
        self.postar(f"/cadastros/clientes/{cliente}/situacao", {"operacao_token": token})
        self.assertEqual(consultar("SELECT ativo FROM clientes WHERE id=%s", (cliente,))[0]["ativo"], 0)
        self.postar(f"/cadastros/clientes/{cliente}/situacao")
        html = self.postar(
            "/clientes",
            {"id": cliente, "nome": "Edição preservada", "cpf": "errado", "telefone": "11999999999"},
        ).get_data(as_text=True)
        self.assertIn("Editar hóspede", html)
        self.assertIn(f'name="id" value="{cliente}"', html)
        with transacao() as cursor:
            for n in range(30):
                cursor.execute(
                    "INSERT INTO clientes (nome,cpf,telefone) VALUES (%s,%s,%s)",
                    (f"Pessoa de teste {n}", f"{n:011}", "11999999999"),
                )
        self.assertIn("Página 1 de 2", self.client.get("/clientes").get_data(as_text=True))
        self.assertIn("Página 2 de 2", self.client.get("/clientes?p=2").get_data(as_text=True))
        self.assertEqual(self.client.get("/clientes?p=-1").status_code, 400)

    def test_pagamentos_concorrentes_respeitam_total(self):
        from financeiro import registrar_pagamento

        cliente, quarto, _ = self.cadastrar()
        reserva = self.reservar(cliente, quarto)
        usuario = consultar("SELECT id FROM usuarios WHERE login='admin'")[0]["id"]
        barreira = Barrier(2)

        def tentar(_):
            barreira.wait(timeout=10)
            try:
                registrar_pagamento(
                    {
                        "reserva_id": reserva["id"],
                        "valor": "200",
                        "forma": "PIX",
                        "status": "Pago",
                        "operacao_token": secrets.token_hex(32),
                    },
                    usuario,
                )
                return "registrado"
            except ValueError:
                return "recusado"

        with ThreadPoolExecutor(max_workers=2) as pool:
            resultados = list(pool.map(tentar, [1, 2]))
        self.assertCountEqual(resultados, ["registrado", "recusado"])
        self.assertEqual(len(consultar("SELECT id FROM pagamentos")), 1)
        self.assertEqual(len(consultar("SELECT id FROM auditoria WHERE evento='pagamento.registrado'")), 1)

    def test_mfa_geral_cobre_recepcao_e_audita_falha(self):
        import pyotp

        from seguranca import cofre_mfa

        self.postar("/sair")
        with patch.dict(app.config, {"REQUIRE_MFA": True}):
            self.postar("/login", {"login": "recepcao", "senha": self.senha})
            self.assertEqual(self.client.get("/").status_code, 302)
            usuario = consultar("SELECT id FROM usuarios WHERE login='recepcao'")[0]["id"]
            self.assertTrue(
                consultar(
                    "SELECT id FROM auditoria WHERE evento='login.recusado' AND usuario_id=%s", (usuario,)
                )
            )
            segredo = pyotp.random_base32()
            executar(
                "INSERT INTO usuario_mfa (usuario_id,segredo) VALUES (%s,%s)",
                (usuario, cofre_mfa().encrypt(segredo.encode()).decode()),
            )
            self.postar(
                "/login", {"login": "recepcao", "senha": self.senha, "codigo": pyotp.TOTP(segredo).now()}
            )
            self.assertEqual(self.client.get("/").status_code, 200)

    def test_exigir_mfa_invalida_sessao_anterior_sem_segundo_fator(self):
        with self.client.session_transaction() as sessao:
            identificador = sessao["sessao_id"]
            sessao.pop("mfa_verificado", None)
        with patch.dict(app.config, {"REQUIRE_MFA": True}):
            self.assertEqual(self.client.get("/").status_code, 302)
        self.assertFalse(consultar("SELECT id FROM sessoes WHERE id=%s", (identificador,)))

    def test_criacao_revogacao_e_contexto_auditados_sem_senha(self):
        usuario = consultar("SELECT id FROM usuarios WHERE login='recepcao'")[0]["id"]
        resultado = app.test_cli_runner().invoke(args=["revogar-sessoes", "recepcao"])
        self.assertEqual(resultado.exit_code, 0, resultado.output)
        self.assertTrue(
            consultar("SELECT id FROM auditoria WHERE evento='usuario.criado' AND registro_id=%s", (usuario,))
        )
        self.assertTrue(
            consultar(
                "SELECT id FROM auditoria WHERE evento='sessoes.revogadas' AND registro_id=%s", (usuario,)
            )
        )
        contexto = consultar("SELECT * FROM auditoria_contexto")
        self.assertTrue(any(c["operador"] for c in contexto))
        self.assertTrue(any(c["requisicao_id"] for c in contexto))
        resultado = app.test_cli_runner().invoke(args=["exportar-auditoria", "--limite", "100"])
        self.assertEqual(resultado.exit_code, 0, resultado.output)
        self.assertNotIn(self.senha, resultado.output)
        self.assertNotIn("senha_hash", resultado.output)
        resposta = self.client.get("/")
        self.assertRegex(resposta.headers["X-Request-ID"], r"^[a-f0-9]{32}$")

    def test_listas_ocultam_documentos_mas_edicao_preserva_dados(self):
        cliente, _, _ = self.cadastrar()
        html = self.client.get("/clientes").get_data(as_text=True)
        self.assertNotIn("52998224725", html)
        self.assertIn("***.***.***-25", html)
        self.assertNotIn("11999999999", html)
        html = self.client.get(f"/clientes?editar={cliente}").get_data(as_text=True)
        self.assertIn('value="52998224725"', html)

    def test_backup_cifrado_restaura_sem_reativar_sessoes(self):
        import tempfile
        from pathlib import Path

        from cryptography.fernet import Fernet

        from backup import criar, ler, restaurar
        from banco import conectar

        destino = os.getenv("DB_RESTORE_TEST")
        if not destino:
            self.skipTest("Configure DB_RESTORE_TEST com banco vazio dedicado ao ensaio.")
        cliente, quarto, _ = self.cadastrar()
        self.reservar(cliente, quarto)
        chave = Fernet.generate_key().decode()
        with tempfile.TemporaryDirectory() as pasta, patch.dict(os.environ, {"BACKUP_ENCRYPTION_KEY": chave}):
            arquivo = Path(pasta) / "hotel.enc"
            criar(arquivo)
            self.assertNotIn(b"52998224725", arquivo.read_bytes())
            self.assertNotIn(b"Fict", arquivo.read_bytes())
            dados = ler(arquivo)
            self.assertEqual(len(dados["tabelas"]["clientes"]["linhas"]), 1)
            with self.assertRaises(FileExistsError):
                criar(arquivo)
            restaurar(arquivo, destino)
            with self.assertRaises(ValueError):
                restaurar(arquivo, destino)
            conexao = conectar(administrativo=True, banco=destino)
            try:
                cursor = conexao.cursor()
                cursor.execute("SELECT cpf FROM clientes")
                self.assertEqual(cursor.fetchone()[0], "52998224725")
                cursor.execute("SELECT COUNT(*) FROM sessoes")
                self.assertEqual(cursor.fetchone()[0], 0)
                cursor.close()
            finally:
                conexao.close()
            with self.assertRaises(ValueError):
                restaurar(arquivo, os.environ["DB_NAME"])
            alterado = bytearray(arquivo.read_bytes())
            alterado[len(alterado) // 2] ^= 1
            adulterado = Path(pasta) / "adulterado.enc"
            adulterado.write_bytes(alterado)
            with self.assertRaises(ValueError):
                ler(adulterado)
            with (
                patch.dict(os.environ, {"BACKUP_ENCRYPTION_KEY": Fernet.generate_key().decode()}),
                self.assertRaises(ValueError),
            ):
                ler(arquivo)

    def test_permissoes_reais_impedem_alterar_acessos_e_apagar_trilha(self):
        if os.getenv("TEST_RESTRICTED_USER") != "1":
            self.skipTest("Configure as contas descartáveis do modelo de permissões.")
        import mysql.connector

        senha_banco = os.environ["DB_PASSWORD"]
        usuario = consultar("SELECT id FROM usuarios WHERE login='admin'")[0]["id"]
        with patch.dict(
            os.environ,
            {
                "DB_USER": "hotel_app",
                "DB_PASSWORD": senha_banco,
                "DB_ADMIN_USER": "hotel_operador",
                "DB_ADMIN_PASSWORD": senha_banco,
            },
        ):
            self.assertEqual(self.client.get("/clientes").status_code, 200)
            for sql in (
                "UPDATE usuarios SET senha_hash=%s WHERE id=%s",
                "UPDATE usuario_mfa SET segredo=%s WHERE usuario_id=%s",
            ):
                with self.assertRaises(mysql.connector.Error):
                    executar(sql, ("modificacao-proibida", usuario))
            with self.assertRaises(mysql.connector.Error):
                executar("DELETE FROM auditoria WHERE usuario_id=%s", (usuario,))
            resultado = app.test_cli_runner().invoke(
                args=[
                    "criar-usuario",
                    "--login",
                    "conta_nova",
                    "--perfil",
                    "recepcao",
                    "--password",
                    "Frase de teste exclusiva com quatro palavras 783!",
                ]
            )
            self.assertEqual(resultado.exit_code, 0, resultado.output)


if __name__ == "__main__":
    unittest.main()
