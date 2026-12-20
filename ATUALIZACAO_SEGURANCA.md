# Atualização de segurança dos dados

Revisão de código e testes locais autorizados pelo proprietário. O proprietário confirmou
que o site ainda não está publicado. Nenhuma base real do hotel foi acessada.

## O que mudou

- Configuração recusa APP_ENV desconhecido, booleanos diferentes de 0/1 e depuração em produção.
- Produção exige cookies seguros, chave MFA válida e MFA de todos os perfis, inclusive recepção.
  Sessões antigas sem comprovação do segundo fator são encerradas quando a exigência é ativada.
- Senhas novas/redefinidas têm 15 a 128 caracteres e avaliação local com zxcvbn.
  A senha não sai do processo e não é enviada a provedores externos. A avaliação
  reduz escolhas previsíveis, sem prometer detectar todas as senhas já vazadas.
- O serviço web usa a conexão DB_USER. Comandos de manutenção usam DB_ADMIN_USER
  e DB_ADMIN_PASSWORD distintos em produção. O lançador web recusa herdar essas
  credenciais, chave de backup ou senha de cadastro inicial.
- O modelo `deploy/permissoes.sql` limita escritas da conta web: não altera senha/perfil,
  não cadastra MFA e não apaga/modifica auditoria. Permite atualizar somente os
  contadores de login e o último passo MFA necessários à autenticação.
- CPF e telefone são parcialmente ocultados nas listas e nascimento mostra apenas
  o ano. A edição autorizada preserva dados completos, necessários à operação.
- Auditoria passa a registrar criação/revogação de contas, conta conhecida em falhas
  de login, leitura de cadastros/relatórios, contexto do CLI e ID de requisição.
  Não grava senhas, CPF, telefone, corpo do formulário ou chave MFA.
- Exportação JSONL permite encaminhar a trilha para um coletor protegido.
- Backups lógicos cifrados com Fernet, chave própria, snapshot consistente e sem
  arquivo temporário em texto aberto. Restauração só em banco separado e vazio.
- Waitress processa cabeçalhos do proxy uma única vez, validando o peer local.
  Inclui limites de conexões, corpo/cabeçalhos e timeout. Ações do CI fixadas por SHA.

## Atualizar sem perder acesso ou dados

1. Fazer backup da versão em uso pela ferramenta confiável do banco/provedor e
   verificar sua recuperação antes de modificar uma instalação real. O novo comando
   de backup requer o novo esquema; ele não substitui a cópia anterior à atualização.
2. Parar o serviço, preservar `.env` e instalar as novas dependências.
3. Usar conta de migração privada para executar `flask --app app iniciar-banco`.
   A atualização cria `auditoria_contexto` sem apagar tabelas existentes.
   A verificação local usa MySQL real e não modifica bancos já instalados do usuário.
4. Criar/aplicar contas dedicadas e privilégios por tabela conforme o modelo SQL.
   O modelo pressupõe contas novas, sem grants globais prévios. Grants adicionais
   de contas antigas precisam ser revisados e revogados pelo administrador.
5. Ainda em modo local e em terminal privado, cadastrar MFA de TODAS as contas ativas.
   Não há código de acesso universal. Identificar o titular antes de substituir seu MFA.
6. Configurar produção com as variáveis abaixo e iniciar pelo lançador recomendado.
7. Criar novo backup, testar restauração isolada e acompanhar os eventos após liberar o acesso.

```dotenv
APP_ENV=production
COOKIE_SECURE=1
REQUIRE_ADMIN_MFA=1
REQUIRE_MFA=1
TRUSTED_HOSTS=hotel.seu-dominio.com.br
TRUST_PROXY=1
TRUSTED_PROXY=127.0.0.1
FLASK_DEBUG=0
```

```powershell
.\.venv\Scripts\python.exe servidor.py --producao
```

O serviço liga apenas a 127.0.0.1:5000. O perfil aceita um único proxy local.
Para topologia diferente, revisar o modelo de confiança e seus testes, sem usar `*`.
O exemplo Nginx precisa de domínio/certificado reais e validação com `nginx -t`
antes de ser aplicado. Não há instalação automática de HTTPS, firewall ou certificado.
Não use ProxyFix junto com este lançador; a normalização já ocorre no Waitress.

## Ambiente privado de operação

Copiar `deploy/operador.env.example` para um arquivo protegido FORA da pasta do site,
por exemplo `C:\HotelOperacao\operador.env`. Proteger o arquivo com as permissões
do sistema operacional e preencher DB_ADMIN_USER, DB_ADMIN_PASSWORD, AUDIT_OPERATOR
e BACKUP_ENCRYPTION_KEY. O serviço web não deve receber essas variáveis.

Gerar uma chave de backup diferente da chave MFA:

```powershell
.\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Guardar a chave no cofre do operador, separadamente dos arquivos .enc. A chave MFA
também precisa de recuperação independente: o backup contém os segredos MFA já cifrados
com a chave do aplicativo. Perder uma dessas chaves pode impedir a recuperação completa.

Exemplo de execução sem colocar senhas na linha de comando:

```powershell
.\.venv\Scripts\python.exe -m dotenv -f C:\HotelOperacao\operador.env run -- .\.venv\Scripts\python.exe -m flask --app app configurar-mfa recepcionista
```

Para migração, usar uma conta de migração nesse ambiente privado. Para manutenção
rotineira, usar o operador de menor privilégio. Senhas existentes não são reavaliadas
automaticamente: substituir contas compartilhadas e credenciais reconhecidamente fracas.

## Backup e recuperação

No mesmo terminal privado, carregar as variáveis do operador conforme o exemplo anterior:

```powershell
python -m flask --app app criar-backup --destino C:\HotelBackups\hotel-data-hora.enc
python -m flask --app app verificar-backup C:\HotelBackups\hotel-data-hora.enc
python -m flask --app app restaurar-backup C:\HotelBackups\hotel-data-hora.enc --destino restore_ensaio --confirmar
```

Esses exemplos pressupõem o Python do ambiente virtual. O diretório de backup deve
estar fora da pasta do aplicativo E de qualquer diretório público. O comando recusa
arquivos existentes. No Windows, configurar ACL da pasta; o argumento de modo de arquivo
do Python não substitui a ACL. Nunca copiar chaves junto dos backups.

O administrador deve criar previamente o banco `restore_ensaio`, vazio e fora de uso,
e conceder ao operador CREATE/REFERENCES/SELECT/INSERT somente nesse destino.
Não é preciso conceder DROP ou DELETE. O banco do hotel nunca é limpo pela restauração.
Um erro depois do DDL pode deixar tabelas vazias no destino; usar outro destino vazio
para repetir o ensaio. A inserção dos dados é transacional.

O formato inclui as tabelas operacionais conhecidas, usuários, configurações MFA cifradas,
tokens de idempotência e auditoria. Exclui sessões e contadores de login, arquivos .env,
chaves, executáveis, rotinas e recursos externos. Não é um backup físico do servidor MySQL.
Após restauração, revisar contas e revogações posteriores à data da cópia antes de
apontar o serviço para o destino. Validar quantidades, reservas, valores e logins.

Limite intencional: 32 MiB por snapshot, porque Fernet trabalha em memória. Para volume
maior, utilizar solução gerenciada com criptografia, cópia consistente e ensaio documentado.
Revisão de formato/esquema é necessária para restaurar entre versões incompatíveis.

Agendar backups e verificar suas falhas; manter cópia fora do servidor e cópia offline/imutável.
Definir retenção, RPO e RTO com o hotel. O código fornece comandos, mas não agenda nem
envia dados a serviços externos automaticamente.

## Auditoria e monitoração

```powershell
python -m flask --app app exportar-auditoria --depois-id 0 --limite 1000
python -m flask --app app limpar-seguranca
```

O exportador gera JSONL para o coletor escolhido pelo operador. Persistir o último ID
confirmado para buscar o lote seguinte. Guardar a trilha em destino protegido contra
alteração e alertar sobre bloqueios, falhas repetidas, permissões negadas e backups ausentes.
AUDIT_OPERATOR identifica o responsável informado no terminal; o nome da conta do sistema
é usado como fallback. Esse rótulo não equivale a uma assinatura ou prova de identidade.
Logs locais no mesmo banco não são imutáveis contra um administrador do banco.

Não registrar query strings do proxy, pois buscas podem conter CPF/nome. Proteger o
acesso a logs e exportações; não incluir cookies, senhas nem chaves nos eventos.

## Testes e limites

Os testes usam exclusivamente DB_NAME iniciado por `test_`. A preparação avançada em
`tests/preparar_banco_ci.py` exige confirmação explícita e credenciais ROOT apenas da
instância descartável, cria contas limitadas e RECRIA `test_restore_seguranca`.
Não rodar esse preparador num servidor com dados do hotel. O CI faz isso em contêiner efêmero.

A revisão não comprova a configuração da hospedagem ou conformidade regulatória.
Criptografia de disco/banco ativo, certificados, firewall, backup fora do servidor,
alertas e retenção dependem da infraestrutura. Os campos do banco ativo não foram
convertidos para criptografia por campo nesta atualização. Mascaramento na interface
reduz exposição visual e não substitui criptografia ou autorização.

## Fontes consultadas

- [OWASP: autenticação](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html)
- [OWASP: auditoria](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)
- [OWASP: segurança de banco](https://cheatsheetseries.owasp.org/cheatsheets/Database_Security_Cheat_Sheet.html)
- [Waitress: confiança de proxy e limites](https://docs.pylonsproject.org/projects/waitress/en/stable/arguments.html)
- [cryptography: Fernet e limite de memória](https://cryptography.io/en/latest/fernet/)

- [GitHub Actions: uso seguro e fixação de ações](https://docs.github.com/en/actions/reference/security/secure-use)
