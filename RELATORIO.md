# Relatório de entrega — 19/12/2026

## Resultado verificado

- **22 testes de integração aprovados**, em 34.854 segundos, com MySQL real.
- Ruff sem ocorrências e compilação dos módulos Python concluída.
- **32 combinações de página/largura** avaliadas no Edge headless com axe-core 4.10.3:
  oito páginas em 1366, 768, 360 e 320px; zero violações nas regras WCAG A/AA avaliadas,
  nenhuma rolagem horizontal da página e nenhum erro de JavaScript.
- A tela de conferência de pagamento também passou pela análise axe.
- Ampliação da fonte raiz para 200% no cadastro sem rolagem horizontal da página.
- Consulta pip-audit: **nenhuma vulnerabilidade conhecida encontrada** nas dependências
  resolvidas na data da revisão. Isso não comprova ausência de falhas desconhecidas.

Ambiente: Windows, Python 3.14.5, MySQL Server 8.0.46, Flask 3.1.3.
Os bancos descartáveis ficaram em instância própria na porta 13309, vinculada a
127.0.0.1. Não foram usadas credenciais ou bancos existentes do hotel. A instância
de testes foi encerrada ao terminar cada execução.

## Melhorias para pessoas idosas e sem conhecimento técnico

Texto principal maior, controles de pelo menos 48px, cores com contraste reforçado,
menu visível e links escritos por extenso. O painel oferece tarefas iniciais; a página
“Como usar” orienta cadastro, reserva, entrada/saída e pagamentos. “Check-in/Check-out”
foram substituídos nos botões por “Registrar entrada/Registrar saída”.

As mensagens permanecem até serem fechadas, erros recebem foco e não apagam dados
preenchidos. O tamanho das letras pode ser ampliado e a preferência persiste localmente.
Há link para pular ao conteúdo, rótulos permanentes, campos opcionais identificados,
teclado e tabelas com área de rolagem focável. A animação de entrada que reduzia a
legibilidade foi removida. Cadastros e históricos usam páginas de 25 registros.

Alteração de situação, entrada/saída, cancelamento e pagamentos têm conferência no
servidor, inclusive sem JavaScript. Essa tela mostra hóspede, quarto e detalhes
pertinentes à ação antes da confirmação.

No navegador foram exercitados login, erro de CPF preservando o nome, cadastro válido,
aviso persistente, preferência de letras após recarregar, cadastro de quarto,
criação de reserva, entrada do hóspede, lançamento e confirmação de pagamento fictício.

## Segurança implementada

Preservados SQL parametrizado, validações Python, hash de senha, transações e bloqueios.
Adicionados MFA TOTP com PyOTP, segredo cifrado com Fernet, recusa de repetição de código,
sessões revogáveis no banco, expiração absoluta/inatividade, limite de login por origem,
hosts explícitos, headers adicionais e modo de produção que exige controles essenciais.

Auditoria grava IDs e eventos junto com a transação de negócio, sem conteúdo dos
formulários, senhas ou CPF. Tokens únicos no banco protegem criações e mudanças de
situação contra reenvio. Pagamentos simultâneos não ultrapassam o total contratado.

O código está separado por responsabilidades: segurança, conferência, auditoria,
idempotência, paginação, reservas, financeiro, validação e acesso ao banco. Comentários
explicam bloqueios e decisões de manutenção. README/CONTRIBUTING orientam evolução.
GitHub Actions repete testes e auditoria de dependências; Dependabot propõe atualizações.
Os workflows não fazem deploy e seu resultado remoto depende da execução pelo GitHub.

## Cobertura dos testes de integração

Contas e administrador inicial; login/bloqueio/revogação; cadastros e duplicidades;
CSRF e permissões; HTML escapado e consultas parametrizadas; reservas, conflitos,
diária preservada, datas e inativos; duas reservas simultâneas; entrada/saída/cancelamento;
pagamentos, limite de total, confirmação idempotente e dois pagamentos concorrentes;
relatórios mensal/anual/personalizado, ano bissexto, gráfico e CSV; domínio não permitido;
MFA cifrado/obrigatoriedade/repetição; sessões inativas/expiradas e redefinição de senha;
conferência sem JavaScript; paginação; edição inválida e reenvio de mudança de situação.

## Pesquisa e preparação de produção

[SECURITY.md](SECURITY.md) contém referências oficiais de Flask, OWASP ASVS 5.0,
W3C/WCAG 2.2 e ANPD, e comparação com os PMS Mews e Cloudbeds. Relaciona riscos,
controles implementados e responsabilidades de infraestrutura/operação.

HTTPS, firewall, criptografia de disco/banco, backups criptografados com restauração
testada, monitoramento, retenção e atendimento aos titulares precisam ser configurados
pelo responsável antes do uso real. O código não realiza esses serviços automaticamente.
MFA dos administradores precisa ser cadastrado antes de ativar o modo produção.

Não foi feito teste com pessoas idosas reais, leitor de tela completo, pentest independente,
ensaio de carga ou restauração de backup do hotel. A análise automatizada não certifica
WCAG, LGPD, PCI DSS, ISO 27001 ou ASVS. Auditoria no banco não é imutável.

Não foram adicionados gateway bancário, estornos, emissão fiscal, descontos, extensão
de reserva nem anonimização automática. Seletores e relatórios devem passar por
avaliação de capacidade se houver grande volume. Nenhuma senha, chave operacional,
dump do banco ou ambiente virtual integra os fontes versionados.

## Git e cópia local

Destino solicitado: https://github.com/luizpego/Sistema_hotel-django.git

Mensagem de commit: `sistema hoteleiro finalizado`.

Pasta solicitada na Área de Trabalho: `sistema hotel finalizazdo`.
As confirmações do push e da cópia são informadas após a execução, na entrega final.
