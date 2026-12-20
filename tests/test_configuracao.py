"""Políticas puras e inicialização segura; não utiliza dados do hotel."""

import os
import unittest
from unittest.mock import patch

import click
from flask import Flask

from banco import conectar
from politicas import ambiente, opcao, validar_senha
from privacidade import mascarar_cpf, mascarar_telefone
from seguranca import configurar
from servidor import configuracao


class ConfiguracaoTest(unittest.TestCase):
    def test_ambiente_e_booleanos_desconhecidos_recusados(self):
        for valor in ("producao", "prodution", "", "Production"):
            with self.subTest(valor=valor), patch.dict(os.environ, {"APP_ENV": valor}):
                with self.assertRaises(RuntimeError):
                    ambiente()
        with patch.dict(os.environ, {"COOKIE_SECURE": "true"}):
            with self.assertRaises(RuntimeError):
                opcao("COOKIE_SECURE")

    def test_producao_recusa_sem_mfa_geral_ou_debug(self):
        for extras in ({"REQUIRE_MFA": "0"}, {"FLASK_DEBUG": "1"}):
            valores = {
                "APP_ENV": "production",
                "COOKIE_SECURE": "1",
                "REQUIRE_MFA": "1",
                "REQUIRE_ADMIN_MFA": "1",
                **extras,
            }
            with patch.dict(os.environ, valores), self.assertRaises(RuntimeError):
                configurar(Flask("recusa_segura"))

    def test_proxy_nao_e_confiado_diretamente_no_flask(self):
        with patch.dict(
            os.environ,
            {
                "APP_ENV": "production",
                "COOKIE_SECURE": "1",
                "REQUIRE_MFA": "1",
                "REQUIRE_ADMIN_MFA": "1",
                "TRUST_PROXY": "1",
            },
        ):
            app = Flask("proxy")
            configurar(app)
            resposta = app.test_client().get(
                "/login", headers={"X-Forwarded-Proto": "https"}, base_url="http://localhost"
            )
            self.assertEqual(resposta.status_code, 308)

    def test_servidor_confia_somente_no_proxy_local(self):
        app = Flask("servidor")
        app.config["TRUST_PROXY"] = True
        with patch.dict(os.environ, {"TRUSTED_PROXY": "127.0.0.1"}):
            valores = configuracao(app)
            self.assertEqual(valores["host"], "127.0.0.1")
            self.assertEqual(valores["trusted_proxy"], "127.0.0.1")
            self.assertEqual(valores["trusted_proxy_count"], 1)
            self.assertTrue(valores["clear_untrusted_proxy_headers"])
            self.assertFalse(valores["expose_tracebacks"])
        with patch.dict(os.environ, {"TRUSTED_PROXY": "*"}), self.assertRaises(RuntimeError):
            configuracao(app)

    def test_admin_em_producao_exige_credenciais_distintas(self):
        with patch.dict(
            os.environ,
            {
                "APP_ENV": "production",
                "DB_USER": "hotel_app",
                "DB_ADMIN_USER": "hotel_app",
                "DB_ADMIN_PASSWORD": "",
            },
        ):
            with patch("banco.mysql.connector.connect") as abrir, self.assertRaises(RuntimeError):
                conectar(administrativo=True)
            abrir.assert_not_called()

    def test_senha_previsivel_recusada_sem_servico_externo(self):
        for senha in ("curta", "passwordpasswordpassword", "12345678901234567890", "aaaaaaaaaaaaaaaaaaaa"):
            with self.subTest(senha=senha), self.assertRaises(click.ClickException):
                validar_senha(senha, "admin")
        validar_senha("Frase exclusiva para teste: lua, barco e montanha!", "admin")

    def test_dados_resumidos_nao_expoem_cpf_e_telefone(self):
        self.assertEqual(mascarar_cpf("52998224725"), "***.***.***-25")
        self.assertEqual(mascarar_telefone("11999999999"), "(**) *****-9999")

    def test_servidor_recusa_segredos_privados_no_processo_web(self):
        app = Flask("segredos")
        app.config.update(PRODUCTION=True, TRUST_PROXY=False)
        for nome in ("DB_ADMIN_PASSWORD", "BACKUP_ENCRYPTION_KEY", "ADMIN_INITIAL_PASSWORD"):
            with patch.dict(os.environ, {nome: "valor-apenas-de-teste"}), self.assertRaises(RuntimeError):
                configuracao(app)

    def test_waitress_normaliza_apenas_cabecalhos_autorizados(self):
        import http.client
        import threading

        from waitress import create_server

        def wsgi(environ, start_response):
            corpo = (
                "|".join(
                    [
                        environ["REMOTE_ADDR"],
                        environ["wsgi.url_scheme"],
                        environ.get("HTTP_X_FORWARDED_HOST", ""),
                    ]
                )
            ).encode()
            start_response("200 OK", [("Content-Type", "text/plain"), ("Content-Length", str(len(corpo)))])
            return [corpo]

        for confiar in (False, True):
            with self.subTest(confiar=confiar), patch.dict(os.environ, {"TRUSTED_PROXY": "127.0.0.1"}):
                app = Flask("peer")
                app.config.update(TRUST_PROXY=confiar, PRODUCTION=False)
                opcoes = configuracao(app)
                opcoes["port"] = 0
                servidor = create_server(wsgi, **opcoes)
                threading.Thread(target=servidor.run, daemon=True).start()
                conexao = http.client.HTTPConnection("127.0.0.1", int(servidor.effective_port), timeout=5)
                try:
                    conexao.request(
                        "GET",
                        "/",
                        headers={
                            "X-Forwarded-For": "192.0.2.12",
                            "X-Forwarded-Proto": "https",
                            "X-Forwarded-Host": "nao-autorizado.example",
                        },
                    )
                    resposta = conexao.getresponse()
                    corpo = resposta.read().decode()
                    self.assertEqual(corpo, "192.0.2.12|https|" if confiar else "127.0.0.1|http|")
                finally:
                    conexao.close()
                    servidor.close()
                    servidor.task_dispatcher.shutdown()


if __name__ == "__main__":
    unittest.main()
