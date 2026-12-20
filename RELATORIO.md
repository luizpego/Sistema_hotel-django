# Relatório da atualização de segurança

Data: 19/12/2026. Commit solicitado: `atualizacao de seguranca`.

O proprietário confirmou que o sistema ainda não está publicado. Esta revisão abrange
o código e a execução local, com dados fictícios em instância MySQL descartável.
Nenhuma base de uso real ou infraestrutura de terceiros foi modificada.

## Alterações

- Configuração estrita de ambiente e booleanos, com recusa de depuração em produção.
- MFA de todos os perfis em produção e encerramento de sessões anteriores sem segundo fator.
- Política local para senhas novas/redefinidas, sem transmitir senhas a serviços externos.
- Separação entre credenciais web e administrativas. O lançador web recusa receber
  credenciais do operador, chave de backup ou senha de cadastro inicial.
- Modelo de privilégios MySQL por tabela/coluna. A conta web não pode mudar senhas,
  perfis, segredo MFA nem remover registros de auditoria.
- CPF/telefone resumidos nas listas e exposição apenas do ano de nascimento.
- Auditoria de criação/revogação de acessos, consultas, falhas por conta conhecida,
  operador do terminal e ID de requisição; exportação JSONL para coletor protegido.
- Backup lógico cifrado com chave exclusiva, snapshot consistente e sem temporário
  aberto. Restauração permitida somente em banco separado vazio, com inserção
  transacional e sem recuperar sessões. Limite deliberado de 32 MiB.
- Lançador Waitress com validação do peer local, limites de recursos e uma única
  normalização de cabeçalhos. Modelos de proxy e permissões incluídos em deploy/.
- Ações de checkout/setup-python fixadas nos SHAs oficiais consultados.

## Validação executada

- **37 testes aprovados**, em 44.760 segundos, sem testes ignorados.
- MySQL 8.0.46 real, incluindo conta web limitada e conta privada de operador.
- Criação, validação e restauração efetiva de backup fictício, recusa de adulteração,
  chave incorreta, sobrescrita de arquivo e banco de destino já ocupado.
- Requisições HTTP reais ao Waitress verificando a política de cabeçalhos do proxy.
- Reservas e pagamentos concorrentes, CSRF, permissões, sessões, MFA e auditoria.
- 32 combinações de página/largura no Edge headless: zero ocorrências nas
  regras de acessibilidade avaliadas, nenhuma rolagem horizontal da página ou erro JS.
- Ruff e compilação Python sem erros. pip-audit sem vulnerabilidades conhecidas
  nas dependências resolvidas na data da execução.
- PDF com fontes incorporadas, extração de texto verificada e página renderizada
  e inspecionada visualmente.

## Uso e limites

O procedimento de migração, contas, MFA, backup e publicação está em
[ATUALIZACAO_SEGURANCA.md](ATUALIZACAO_SEGURANCA.md). O
[PDF resumido](docs/relatorio-atualizacao-seguranca.pdf) acompanha esta entrega.

Antes de publicar, aplicar as contas e grants no ambiente definitivo, cadastrar MFA,
configurar HTTPS, certificado, firewall, criptografia de disco/banco ativo, cofre de
chaves, agenda/cópia externa de backups e alertas. Esses serviços não foram instalados
automaticamente. O Nginx é um modelo e deve ser validado no host definitivo.

O banco ativo não recebeu criptografia por campo. Mascaramento não substitui
autorização ou criptografia de armazenamento. Logs no banco não são imutáveis contra
seu administrador; exportação e proteção externas dependem da operação.
Não há certificação regulatória, pentest de hospedagem, ensaio de carga nem garantia
de ausência de falhas desconhecidas. O resultado remoto do CI deve ser acompanhado
no GitHub; a aprovação registrada aqui corresponde aos testes locais executados.

## Referências

As fontes oficiais consultadas e os detalhes das decisões constam de
[ATUALIZACAO_SEGURANCA.md](ATUALIZACAO_SEGURANCA.md): OWASP (autenticação, auditoria
e banco), Waitress, cryptography/Fernet e GitHub Actions.
