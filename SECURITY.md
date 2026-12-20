# Segurança e privacidade

Esta versão implementa controles de defesa em camadas. Não constitui certificação
OWASP, PCI DSS, ISO 27001 ou de conformidade com a LGPD. Nenhum software pode garantir
segurança absoluta; operação, infraestrutura, treinamento e revisões contínuas são necessários.

## Atualização aplicada

O procedimento atual de migração e operação está em
[ATUALIZACAO_SEGURANCA.md](ATUALIZACAO_SEGURANCA.md). Os modelos de privilégios e
proxy ficam em `deploy/`. Não foram aplicados automaticamente à infraestrutura real.
A proteção de disco/banco em uso ainda depende da hospedagem; o backup lógico oferecido
pelo aplicativo é cifrado com chave exclusiva e tem limite de 32 MiB.

## Riscos e controles

| Risco | Controle no código | Responsabilidade operacional |
| --- | --- | --- |
| Acesso indevido | Hash scrypt do Werkzeug, CSRF, dois perfis, conta individual, revogação por banco | Revisar contas e permissões; proibir contas compartilhadas |
| Tentativas de login | Bloqueio por conta após 5 erros por 15 min; limite compartilhado de 40 tentativas/IP/janela de 15 min, inclusive contas inexistentes | Rate limit no proxy, alertas e proteção contra DDoS; IP compartilhado pode limitar vários usuários |
| Roubo de senha | TOTP PyOTP configurável para qualquer conta, obrigatório para todos os perfis em modo produção, segredo cifrado com Fernet e recusa de código reutilizado | TOTP não é resistente a phishing; proteger o autenticador e o terminal administrativo |
| Sessão roubada | Cookie HttpOnly/SameSite, Secure em produção; registro revogável no banco; inatividade 30 min e limite absoluto 8 h | HTTPS, relógio sincronizado, bloquear a estação de trabalho |
| XSS/clickjacking | Escape Jinja, CSP sem inline, object-src none, frame-ancestors none, DENY, nosniff | Não introduzir conteúdo HTML confiável vindo de cadastros |
| Injeção e integridade | SQL parametrizado, tabelas permitidas por lista fixa, Decimal, constraints e transações | Privilégio mínimo MySQL, atualizações e restauração testada |
| Reservas/pagamentos concorrentes | Bloqueio de linhas e tokens de idempotência persistentes em criações | Tratar deadlocks com nova tentativa orientada; nunca apagar histórico manualmente |
| Vazamento de dados | No-store, no-referrer, CPF parcial na seleção de reservas, sem dados pessoais nos eventos | Criptografia do disco/banco e dos backups, retenção, controle de exportações e logs do proxy |
| Abuso de recursos | Limites de corpo, quantidade e memória de campos, timeout de conexão, hosts permitidos | Limites de conexões no proxy/WSGI e monitoramento de capacidade |
| Falta de rastreabilidade | Eventos com ID do operador, entidade, ID do registro e data na mesma transação | Exportar eventos para armazenamento protegido contra alteração; banco não é trilha imutável |
| Dependências vulneráveis | Versões fixadas, pipeline de testes/pip-audit e Dependabot | Revisar e aplicar atualizações; acompanhar CI; não fazer atualização automática sem testes |

Os limites por IP usam HMAC e não persistem IP bruto. O identificador ainda pode ser
dado pseudonimizado: aplique política de acesso e retenção. Não há armazenamento de
PAN/CVV nem processamento de cartão: “Cartão” é apenas a forma de um pagamento externo.
Um futuro gateway deve usar checkout/tokenização do provedor e avaliação do escopo PCI.

## Antes de disponibilizar em rede

1. Fazer backup e testar a restauração em um banco separado antes de atualizar.
   Rodar `flask --app app iniciar-banco` com conta de migração. As tabelas adicionais
   são criadas sem apagar registros; versões anteriores de tabelas não são convertidas automaticamente.
2. Criar uma conta MySQL de execução. Conceder SELECT/INSERT/UPDATE nas tabelas de
   negócio; em auditoria apenas INSERT (SELECT só para o administrador consultar).
   Conceder SELECT/INSERT/UPDATE/DELETE em sessoes e limites_login;
   SELECT/INSERT/UPDATE em operacoes; a conta do terminal precisa manter usuario_mfa
   e usuarios. Não conceder CREATE, DROP, GRANT, FILE nem privilégios globais ao serviço web.
   Se forem usadas contas distintas para CLI e web, configure variáveis do terminal antes do comando.
3. Gerar SECRET_KEY e MFA_ENCRYPTION_KEY separadas, proteger `.env` com ACL de Windows
   ou cofre do provedor. Nunca enviar chaves para Git ou e-mail. Backups do banco
   contêm segredos TOTP cifrados: guardar sua chave de recuperação em outro local.
   Perder a chave impede o login MFA; recuperá-la do cofre ou refazer o cadastro MFA pelo terminal autorizado.
4. Ativar MFA de cada operador ainda em modo local; só então configurar
   `APP_ENV=production`, `COOKIE_SECURE=1`, `REQUIRE_ADMIN_MFA=1`, `REQUIRE_MFA=1` e `TRUSTED_HOSTS`
   com o domínio real. O modo produção recusa configurações essenciais ausentes.
5. Usar Waitress ligado apenas a 127.0.0.1 atrás de proxy HTTPS com certificado válido,
   TLS 1.2/1.3, redirecionamento HTTP e renovação monitorada. Não publicar `app.run`.
   Se habilitar `TRUST_PROXY=1`, aceitar tráfego WSGI apenas desse único proxy controlado,
   sobrescrevendo X-Forwarded-For e X-Forwarded-Proto. Sem isso, cabeçalhos podem ser forjados.
   HSTS cobre o host atual; subdomínios/preload só devem ser ativados depois de avaliar todo o domínio.
6. Bloquear portas do MySQL na internet. Banco remoto exige `DB_SSL_CA`, CA confiável
   e nome DNS correspondente ao certificado. Usar criptografia de disco/volume para dados em repouso.
7. Configurar backups diários criptografados, cópia fora do servidor e uma cópia imutável/offline.
   Definir RPO/RTO e retenção com o hotel. Testar mensalmente a restauração em ambiente isolado
   e registrar a data e o resultado. `mysqldump --single-transaction --no-tablespaces`
   pode ser usado com conta própria e `--login-path` configurado no mysql_config_editor;
   nunca incluir senha na linha de comando nem guardar dump em static, no Git ou em pasta pública.
8. Agendar diariamente `flask --app app limpar-seguranca`. Não apaga auditoria nem
   tokens de operações concluídas. Definir retenção de auditoria e crescimento do banco,
   exportando a trilha antes de qualquer descarte autorizado.
9. Monitorar erros 5xx, bloqueios de login, falhas de backup, certificados e espaço em disco.
   Logs de acesso do proxy devem omitir queries: buscas podem conter CPF/nome.

## Incidentes e LGPD

O hotel deve registrar finalidades e bases legais, dados mínimos necessários, responsáveis,
prazos de retenção, fornecedores e canal de atendimento aos titulares. Desativar um hóspede
preserva seus dados e não equivale a excluir/anonimizar. Exclusão, correção e exportação
individual exigem procedimento com verificação de identidade e análise das retenções legais.
Não existe consentimento genérico obrigatório implementado: a base legal depende da operação.

Em incidente, isolar o acesso afetado, revogar sessões, preservar evidências com acesso restrito,
restaurar uma cópia verificada e avaliar comunicações obrigatórias com o responsável por
privacidade, conforme a regulamentação vigente da ANPD. Não publicar dados de hóspedes
em issues. Reportar ao mantenedor por canal privado definido pelo hotel.

## Pesquisa usada nesta revisão

Consultas realizadas em 19/12/2026. São referências de projeto; não são certificações do aplicativo.

- [Flask — Security Considerations](https://flask.palletsprojects.com/en/stable/web-security/): headers, cookies, hosts e limites de recursos.
- [OWASP ASVS 5.0.0](https://asvs.owasp.org/): base para requisitos de autenticação, autorização, validação e auditoria; sem alegar verificação integral dos níveis ASVS.
- [W3C — Older Users](https://www.w3.org/WAI/older-users/): necessidades de pessoas idosas atendidas por padrões de acessibilidade.
- [WCAG 2.2 — Contraste](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html): 4,5:1 para texto comum e 3:1 para texto grande.
- [WCAG 2.2 — Tamanho dos alvos](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html): critério AA de 24px com exceções; adotamos controles de pelo menos 48px como meta mais confortável.
- [Mews — Security](https://www.mews.com/en/security-at-mews): referência de PMS com MFA, gestão de acessos, backups e segurança de pagamentos.
- [Cloudbeds — Security](https://www.cloudbeds.com/security/): referência de PMS com menor privilégio, MFA e segurança no ciclo de desenvolvimento.
- [Cloudbeds — recursos e PCI DSS](https://myfrontdesk.cloudbeds.com/hc/en-us/articles/227167088-Cloudbeds-Security-Features-and-PCI-DSS-Certification): contas individuais, perfis e cofre de pagamentos externo.
- [ANPD — guia de segurança para agentes de pequeno porte](https://www.gov.br/anpd/pt-br/centrais-de-conteudo/materiais-educativos-e-publicacoes/guia-orientativo-sobre-seguranca-da-informacao-para-agentes-de-tratamento-de-pequeno-porte): medidas técnicas e administrativas, treinamento e backups.
- [PyOTP — documentação](https://pyauth.github.io/pyotp/): integração TOTP e prevenção de repetição.
