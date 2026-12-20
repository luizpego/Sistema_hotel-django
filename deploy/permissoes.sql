-- Modelo para administrador do MySQL. Criar contas com senhas exclusivas ANTES destes GRANTs.
-- Ajustar banco e hosts. Não aplicar em contas que já possuam privilégios globais.
-- A execução não usa root e não pode alterar senhas, perfis nem a configuração MFA.
GRANT SELECT,INSERT,UPDATE ON sistema_hotel.clientes TO 'hotel_app'@'localhost';
GRANT SELECT,INSERT,UPDATE ON sistema_hotel.quartos TO 'hotel_app'@'localhost';
GRANT SELECT,INSERT,UPDATE ON sistema_hotel.funcionarios TO 'hotel_app'@'localhost';
GRANT SELECT,INSERT,UPDATE ON sistema_hotel.reservas TO 'hotel_app'@'localhost';
GRANT SELECT,INSERT,UPDATE ON sistema_hotel.pagamentos TO 'hotel_app'@'localhost';
GRANT SELECT,INSERT,UPDATE ON sistema_hotel.operacoes TO 'hotel_app'@'localhost';
GRANT SELECT ON sistema_hotel.usuarios TO 'hotel_app'@'localhost';
GRANT UPDATE (tentativas,bloqueado_ate) ON sistema_hotel.usuarios TO 'hotel_app'@'localhost';
GRANT SELECT ON sistema_hotel.usuario_mfa TO 'hotel_app'@'localhost';
GRANT UPDATE (ultimo_passo) ON sistema_hotel.usuario_mfa TO 'hotel_app'@'localhost';
GRANT SELECT,INSERT,UPDATE,DELETE ON sistema_hotel.sessoes TO 'hotel_app'@'localhost';
GRANT SELECT,INSERT,UPDATE,DELETE ON sistema_hotel.limites_login TO 'hotel_app'@'localhost';
GRANT INSERT ON sistema_hotel.auditoria TO 'hotel_app'@'localhost';
GRANT INSERT ON sistema_hotel.auditoria_contexto TO 'hotel_app'@'localhost';

-- Operador privado: criação/revogação de acessos, leitura para backup e exportação de eventos.
GRANT SELECT ON sistema_hotel.* TO 'hotel_operador'@'localhost';
GRANT INSERT,UPDATE ON sistema_hotel.usuarios TO 'hotel_operador'@'localhost';
GRANT INSERT,UPDATE ON sistema_hotel.usuario_mfa TO 'hotel_operador'@'localhost';
GRANT DELETE ON sistema_hotel.sessoes TO 'hotel_operador'@'localhost';
GRANT INSERT ON sistema_hotel.auditoria TO 'hotel_operador'@'localhost';
GRANT INSERT ON sistema_hotel.auditoria_contexto TO 'hotel_operador'@'localhost';

-- Conta de migração usada somente durante a atualização, com acesso privado no CLI.
GRANT SELECT,CREATE,ALTER,INDEX,REFERENCES ON sistema_hotel.* TO 'hotel_migracao'@'localhost';
-- Conceder INSERT nas tabelas de auditoria ao migrador se outros comandos CLI forem utilizados.
-- Para ensaio de restauração, conceder CREATE,REFERENCES,SELECT,INSERT apenas no banco
-- restore_... previamente criado e vazio. Nunca conceder DROP ou DELETE para restaurar.
