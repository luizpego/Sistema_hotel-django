# Como evoluir o sistema

1. Crie uma branch curta e descreva o comportamento alterado e seus riscos.
2. Mantenha SQL fora do JavaScript. Valores usam parâmetros; nomes de tabela vêm de listas fixas.
3. Coloque regras transacionais em serviços. Alteração e auditoria devem confirmar ou desfazer juntas.
4. Preserve a ordem de bloqueios de linhas e acrescente teste de concorrência se alterar disponibilidade/financeiro.
5. Para POSTs que criam operações, mantenha CSRF e idempotência. Desabilitar botão no navegador não basta.
6. Para migrações, prefira mudanças aditivas, faça backup e teste com dados fictícios. Não edite bancos de clientes em testes.
7. Mantenha rótulos visíveis, texto simples, alvos de pelo menos 48px, contraste, teclado e reflow em 320px.
   Erros não podem apagar campos preenchidos nem desaparecer automaticamente.
8. Evite comentários que apenas repetem uma linha. Explique contratos, limitações e decisões difíceis.
9. Execute Ruff, testes e pip-audit. Para telas, avalie desktop/celular, ampliação de texto, teclado e leitor de tela.
10. Atualize README/SECURITY/RELATORIO quando houver alteração relevante; nunca inclua `.env`, dumps ou dados de hóspedes.

Revise dependências propostas pelo Dependabot e execute testes antes de mesclar.
Os workflows têm permissão apenas de leitura do repositório e não publicam o sistema.
