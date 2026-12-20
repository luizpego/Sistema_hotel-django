-- MySQL 8.0.16+. Execute dentro de um banco vazio com charset utf8mb4.
CREATE TABLE IF NOT EXISTS clientes (
 id INT AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(100) NOT NULL,
 cpf CHAR(11) NOT NULL UNIQUE, telefone VARCHAR(11) NOT NULL,
 nascimento DATE NULL, email VARCHAR(100) NOT NULL DEFAULT '',
 ativo BOOLEAN NOT NULL DEFAULT TRUE
) ENGINE=InnoDB;

-- Adições compatíveis com bancos anteriores. iniciar-banco não apaga dados.
CREATE TABLE IF NOT EXISTS auditoria (
 id BIGINT AUTO_INCREMENT PRIMARY KEY, usuario_id INT NULL,
 evento VARCHAR(60) NOT NULL, entidade VARCHAR(30) NOT NULL DEFAULT '',
 registro_id INT NULL, criado_em DATETIME NOT NULL,
 INDEX auditoria_data (criado_em)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS sessoes (
 id CHAR(64) PRIMARY KEY, usuario_id INT NOT NULL,
 expira_em DATETIME NOT NULL, ultima_atividade DATETIME NOT NULL,
 INDEX sessoes_usuario (usuario_id), INDEX sessoes_expiracao (expira_em)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS auditoria_contexto (
 auditoria_id BIGINT PRIMARY KEY, requisicao_id CHAR(32) NULL,
 operador VARCHAR(100) NOT NULL DEFAULT '',
 FOREIGN KEY (auditoria_id) REFERENCES auditoria(id) ON DELETE RESTRICT
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS usuario_mfa (
 usuario_id INT PRIMARY KEY, segredo VARCHAR(255) NOT NULL, ultimo_passo BIGINT NOT NULL DEFAULT -1
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS limites_login (
 origem CHAR(64) NOT NULL, janela DATETIME NOT NULL, tentativas INT NOT NULL,
 PRIMARY KEY (origem,janela), INDEX limites_data (janela)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS operacoes (
 token CHAR(64) PRIMARY KEY, usuario_id INT NOT NULL, escopo VARCHAR(30) NOT NULL,
 registro_id INT NULL, criado_em TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS quartos (
 id INT AUTO_INCREMENT PRIMARY KEY, numero INT NOT NULL UNIQUE,
 tipo VARCHAR(30) NOT NULL, valor_diaria DECIMAL(10,2) NOT NULL,
 valor_mensal DECIMAL(10,2) NOT NULL DEFAULT 0, capacidade INT NOT NULL DEFAULT 1,
 banheiro BOOLEAN NOT NULL DEFAULT FALSE,
 status VARCHAR(20) NOT NULL DEFAULT 'desocupado', ativo BOOLEAN NOT NULL DEFAULT TRUE,
 CHECK (valor_diaria > 0 AND valor_mensal >= 0 AND capacidade > 0),
 CHECK (status IN ('ocupado','desocupado'))
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS funcionarios (
 id INT AUTO_INCREMENT PRIMARY KEY, nome VARCHAR(100) NOT NULL,
 cpf CHAR(11) NOT NULL UNIQUE, telefone VARCHAR(11) NOT NULL,
 cargo VARCHAR(60) NOT NULL, ativo BOOLEAN NOT NULL DEFAULT TRUE
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS usuarios (
 id INT AUTO_INCREMENT PRIMARY KEY, login VARCHAR(60) NOT NULL UNIQUE,
 senha_hash VARCHAR(255) NOT NULL, perfil VARCHAR(20) NOT NULL,
 ativo BOOLEAN NOT NULL DEFAULT TRUE, tentativas INT NOT NULL DEFAULT 0,
 bloqueado_ate DATETIME NULL, CHECK (perfil IN ('admin','recepcao'))
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS reservas (
 id INT AUTO_INCREMENT PRIMARY KEY, cliente_id INT NOT NULL, quarto_id INT NOT NULL,
 funcionario_id INT NULL, entrada DATE NOT NULL, saida DATE NOT NULL,
 diaria DECIMAL(10,2) NOT NULL, total DECIMAL(12,2) NOT NULL,
 status VARCHAR(20) NOT NULL DEFAULT 'reservada',
 checkin_em DATETIME NULL, checkout_em DATETIME NULL,
 FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE RESTRICT,
 FOREIGN KEY (quarto_id) REFERENCES quartos(id) ON DELETE RESTRICT,
 FOREIGN KEY (funcionario_id) REFERENCES funcionarios(id) ON DELETE RESTRICT,
 INDEX disponibilidade (quarto_id,status,entrada,saida),
 CHECK (saida > entrada AND diaria > 0 AND total > 0),
 CHECK (status IN ('reservada','hospedada','finalizada','cancelada'))
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS pagamentos (
 id INT AUTO_INCREMENT PRIMARY KEY, reserva_id INT NOT NULL,
 valor DECIMAL(12,2) NOT NULL, forma VARCHAR(20) NOT NULL,
 status VARCHAR(10) NOT NULL, recebido_em DATETIME NULL,
 FOREIGN KEY (reserva_id) REFERENCES reservas(id) ON DELETE RESTRICT,
 CHECK (valor > 0), CHECK (status IN ('Pendente','Pago')),
 CHECK (forma IN ('Dinheiro','Cartao','PIX','Transferencia'))
) ENGINE=InnoDB;
