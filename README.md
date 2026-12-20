# Hotel Barbosa — sistema hoteleiro

Aplicação **Flask + MySQL**, com interface em português para pessoas sem conhecimento
técnico. O nome histórico do repositório contém “django”, mas o projeto não usa Django.

## Atualização de segurança dos dados

Leia [ATUALIZACAO_SEGURANCA.md](ATUALIZACAO_SEGURANCA.md) antes de atualizar uma
instalação. A versão passa a exigir MFA para todos em produção, senhas novas menos
previsíveis, credenciais privadas para o CLI e esquema de auditoria adicional.
O lançador recomendado é `python servidor.py` (local) ou `python servidor.py --producao`.
Backups cifrados e restauração em banco separado estão disponíveis pelo CLI.

## O que esta versão oferece

- Hóspedes, quartos e funcionários: cadastro, busca, edição e desativação com histórico.
- Reservas por período, consulta de disponibilidade, entrada e saída de hóspedes.
- Pagamentos parciais, confirmação de recebimento e relatórios mensais/anuais/personalizados.
- Texto maior, botões de pelo menos 48px, contraste reforçado, navegação por teclado,
  ajuda passo a passo, avisos persistentes e confirmação antes de ações importantes.
- Preservação dos campos após erros, controle para ampliar letras e listas em páginas de 25 registros.
- Contas individuais, perfis administrador/recepção, MFA TOTP, sessões revogáveis,
  auditoria e prevenção de reenvios de reservas/pagamentos/alterações de situação.

## Instalar no Windows (responsável técnico)

Requisitos: Python 3.11+ e MySQL 8.0.16+ com InnoDB. O Workbench é uma interface;
o serviço MySQL também precisa estar instalado e iniciado. Abra o terminal nesta pasta:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(64))"
.\.venv\Scripts\python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Copie a primeira chave para `SECRET_KEY` e a segunda para `MFA_ENCRYPTION_KEY` no `.env`.
Guarde a chave MFA em um cofre separado do backup do banco. Preencha DB_HOST, DB_PORT,
DB_NAME, DB_USER e DB_PASSWORD. Não há senha ou banco de uso real incluído na entrega.

Crie no MySQL um banco vazio `sistema_hotel` com charset utf8mb4 e uma conta dedicada.
Não use root na aplicação. A conta de instalação precisa de CREATE/REFERENCES e
privilégios nas tabelas para inicializar o esquema. Use senha exclusiva definida pelo administrador.

```powershell
.\.venv\Scripts\python -m flask --app app iniciar-banco
.\.venv\Scripts\python -m flask --app app criar-usuario --login administrador --perfil admin
.\.venv\Scripts\waitress-serve --host=127.0.0.1 --port=5000 app:app
```

O comando solicita a senha sem exibi-la e exige 15 a 128 caracteres. Acesse
http://127.0.0.1:5000. Não existe conta/senha padrão. O `.env` é carregado a partir
da pasta do aplicativo, independentemente da pasta em que o terminal foi aberto.

Após instalar as tabelas, retire CREATE/REFERENCES e use privilégios por tabela,
conforme [SECURITY.md](SECURITY.md). O servidor web não precisa de permissão de migração.

## Atualizar uma instalação existente

1. Faça backup e confirme sua restauração num banco separado.
2. Pare o processo web durante a atualização, preservando `.env` e banco existentes.
3. Atualize os fontes e instale `requirements.txt` no ambiente virtual.
4. Execute `flask --app app iniciar-banco` com a conta de migração. As tabelas
   de segurança são aditivas; nenhum registro antigo é removido. O comando não transforma
   esquemas anteriores incompatíveis: compare a estrutura com `banco.sql` antes de atualizar.
5. Entre novamente: cookies de sessões da versão anterior deixam de ser aceitos.
6. Configure MFA de todos os operadores antes de ativar o modo de produção.

## Contas e autenticação em duas etapas

Em produção, forneça DB_ADMIN_USER/DB_ADMIN_PASSWORD somente ao terminal privado,
conforme [ATUALIZACAO_SEGURANCA.md](ATUALIZACAO_SEGURANCA.md). A conta web não deve
criar usuários, redefinir senhas ou cadastrar MFA. Senhas novas são avaliadas localmente;
15 caracteres sozinhos não bastam se a sequência for previsível.


```powershell
.\.venv\Scripts\python -m flask --app app criar-usuario --login recepcionista --perfil recepcao
.\.venv\Scripts\python -m flask --app app configurar-mfa administrador
.\.venv\Scripts\python -m flask --app app redefinir-senha administrador
.\.venv\Scripts\python -m flask --app app revogar-sessoes administrador
.\.venv\Scripts\python -m flask --app app desativar-usuario recepcionista
.\.venv\Scripts\python -m flask --app app limpar-seguranca
```

`configurar-mfa` mostra uma chave/URI apenas no terminal privado do administrador.
Cadastre-a no aplicativo autenticador e confirme o código solicitado. Não grave essa
saída em logs nem em capturas de tela. Para substituir um autenticador perdido, repita
o comando após verificar a identidade do usuário. Não há bypass por código universal.
O último código utilizado não pode ser reutilizado; aguarde o próximo código para entrar.
O passo do TOTP usa UTC, independentemente do fuso do servidor.

Na tela de entrada, abra “Minha conta usa código de segurança” e preencha os seis dígitos.
Em produção, todas as contas precisam de MFA; a opção também está disponível à recepção.
Redefinir senha e configurar MFA revogam as sessões abertas. Recuperação de acesso é
feita pelo responsável via terminal; não há recuperação por e-mail nesta versão.

O cadastro de funcionários descreve a equipe e não cria contas de acesso.
Administradores mantêm quartos/funcionários, desativam cadastros e acessam relatórios.
A recepção consulta quartos, mantém hóspedes e opera hospedagens/pagamentos.
As permissões são verificadas no servidor e não dependem de esconder botões.

`criar-admin` permanece disponível para instalações automatizadas: lê
ADMIN_INITIAL_LOGIN/ADMIN_INITIAL_PASSWORD do ambiente e preserva contas já existentes.
Remova a senha inicial do ambiente após a criação.

## Publicação em rede

Leia [SECURITY.md](SECURITY.md) antes de expor o serviço. Configure proxy HTTPS,
certificado válido, firewall, backup e monitoramento. No `.env`:

```dotenv
APP_ENV=production
COOKIE_SECURE=1
REQUIRE_ADMIN_MFA=1
REQUIRE_MFA=1
TRUSTED_HOSTS=hotel.seu-dominio.com.br
TRUST_PROXY=0
```

Habilite `TRUST_PROXY=1` somente se um único proxy controlado sobrescrever os cabeçalhos
encaminhados e a porta WSGI não estiver acessível por outras máquinas. Use o lançador `python servidor.py --producao`, que configura essa confiança no Waitress uma única vez.
MySQL remoto em produção exige DB_SSL_CA e verificação do certificado/nome do servidor.
O modo de produção exige as chaves e não aceita root nem senha de banco vazia.
Esses controles não instalam certificado, criptografia de disco, firewall ou backups.

## Regras de negócio importantes

- Datas de reserva não se sobrepõem no mesmo quarto. O dia de saída pode ser a entrada
  da próxima reserva. Uma transação bloqueia o quarto ao confirmar a reserva.
- O total é o número de noites reservadas multiplicado pela diária registrada na
  reserva; mudanças futuras na diária não alteram contratos existentes.
- Entrada só ocorre dentro do período reservado e com quarto fisicamente livre.
  Saída libera o quarto, registra a data real e preserva o valor contratado.
- Reserva sem entrada/pagamentos pode ser cancelada. Com pagamentos, o cancelamento
  é bloqueado: esta versão não implementa estornos.
- A soma de pagamentos e pendências não pode superar o total contratado. Reenviar
  o mesmo formulário não duplica reserva ou pagamento; confirmar recebimento é idempotente.
- Desativar preserva o histórico e é bloqueado por reservas ativas. Reenviar a mesma
  alteração de situação não desfaz acidentalmente a primeira alteração.
- “Cartão” indica uma forma externa de recebimento. Não há campos para número/CVV.
- Relatórios usam a data de recebimento; pendências incluem todos os lançamentos ainda
  abertos, mesmo fora do período. Saldos que não foram lançados não entram como pendência.
- O valor mensal do quarto é informativo. Não há cobrança mensal automática.
- Horários operacionais são de America/Sao_Paulo, armazenados sem fuso no MySQL.
  Servidor e estações precisam de relógios sincronizados.

## Estrutura para manutenção

| Arquivo | Responsabilidade |
| --- | --- |
| app.py | Rotas, cadastros e relatórios; adapta requisições a serviços |
| seguranca.py | Políticas de ambiente, autenticação, MFA, sessões, CSRF e headers |
| financeiro.py | Regras transacionais e limites dos pagamentos |
| reserva.py | Disponibilidade, cálculo e movimentação das hospedagens |
| backup.py / servidor.py | Backup cifrado, restauração isolada e entrada WSGI segura |
| politicas.py / privacidade.py | Configuração estrita, política local de senhas e mascaramento |
| auditoria.py | Eventos mínimos, no mesmo commit da operação |
| operacoes.py | Tokens únicos de idempotência persistentes |
| paginacao.py | Contagem e limites de consultas das listas |
| banco.py / banco.sql | Conexões, transações e esquema aditivo |
| validacao.py / relogio.py | Validações e relógio operacional compartilhado |
| templates/ / static/ | Telas Jinja, CSS e JS progressivo local |
| tests/test_sistema.py | Integração com MySQL real, inclusive concorrência |

Os comentários explicam decisões de segurança, bloqueios e contratos de manutenção.
Não existe criptografia própria: Werkzeug, PyOTP e cryptography fornecem os mecanismos.
Veja [CONTRIBUTING.md](CONTRIBUTING.md) para critérios de alteração.

## Testes e evolução

Crie um banco **descartável** cujo nome comece com `test_`, configure DB_NAME/DB_USER/
DB_PASSWORD e uma SECRET_KEY de teste. Configure MFA_ENCRYPTION_KEY com uma chave de
teste, APP_ENV=local, COOKIE_SECURE=0 e REQUIRE_ADMIN_MFA=0 e REQUIRE_MFA=0.
**A suíte limpa as tabelas desse banco a cada teste. Nunca use o banco do hotel.**

```powershell
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\ruff check .
.\.venv\Scripts\python -m unittest discover -s tests -v
.\.venv\Scripts\python -m pip_audit -r requirements.txt
```

O GitHub Actions repete os testes com MySQL descartável. Dependabot propõe atualizações.
O sucesso remoto depende da execução do workflow no GitHub; não substitui os testes locais.
Resultados desta revisão estão em [RELATORIO.md](RELATORIO.md) e no [PDF resumido](docs/relatorio-atualizacao-seguranca.pdf).

## Limites e operação contínua

Não inclui emissão fiscal, gateway bancário, estornos, descontos, extensão de estadia,
cobrança de atraso, alteração de reservas nem política automatizada de exclusão/anonimização.
Os históricos de cadastros/reservas/pagamentos são paginados; seletores e relatórios ainda
podem crescer e exigem avaliação de capacidade em hotéis de grande volume.
Não há garantia de disponibilidade, auditoria imutável, certificação WCAG/LGPD/PCI nem
teste com usuários idosos reais realizado nesta entrega. Combine testes automatizados
com avaliação por usuários, leitor de tela e operação de restauração de backups.
