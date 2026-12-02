CREATE DATABASE IF NOT EXISTS asterisk_billing
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'asterisk_user'@'127.0.0.1' IDENTIFIED BY 'DbHeslo2026!';
GRANT ALL PRIVILEGES ON asterisk_billing.* TO 'asterisk_user'@'127.0.0.1';
FLUSH PRIVILEGES;

USE asterisk_billing;

CREATE TABLE IF NOT EXISTS accounts (
    accountcode VARCHAR(32) PRIMARY KEY,
    owner_name VARCHAR(100) NOT NULL,
    balance DECIMAL(10, 4) NOT NULL DEFAULT 0.0000,
    currency CHAR(3) NOT NULL DEFAULT 'CZK',
    active TINYINT(1) NOT NULL DEFAULT 1,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS tariff_rates (
    id INT AUTO_INCREMENT PRIMARY KEY,
    prefix VARCHAR(16) NOT NULL UNIQUE,
    destination_name VARCHAR(64) NOT NULL,
    rate_per_min DECIMAL(10, 4) NOT NULL,
    connection_fee DECIMAL(10, 4) NOT NULL DEFAULT 0.0000,
    initial_sec INT NOT NULL DEFAULT 1,
    increment_sec INT NOT NULL DEFAULT 1,
    INDEX idx_prefix (prefix)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS cdr (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    calldate DATETIME NOT NULL,
    clid VARCHAR(80) NOT NULL DEFAULT '',
    src VARCHAR(80) NOT NULL DEFAULT '',
    dst VARCHAR(80) NOT NULL DEFAULT '',
    dcontext VARCHAR(80) NOT NULL DEFAULT '',
    channel VARCHAR(80) NOT NULL DEFAULT '',
    dstchannel VARCHAR(80) NOT NULL DEFAULT '',
    lastapp VARCHAR(80) NOT NULL DEFAULT '',
    lastdata VARCHAR(80) NOT NULL DEFAULT '',
    duration INT NOT NULL DEFAULT 0,
    billsec INT NOT NULL DEFAULT 0,
    disposition VARCHAR(45) NOT NULL DEFAULT '',
    amaflags VARCHAR(32) NOT NULL DEFAULT '',
    accountcode VARCHAR(32) NOT NULL DEFAULT '',
    uniqueid VARCHAR(150) NOT NULL DEFAULT '',
    userfield VARCHAR(255) NOT NULL DEFAULT '',
    applied_prefix VARCHAR(16) DEFAULT NULL,
    rate_per_min DECIMAL(10, 4) DEFAULT NULL,
    call_cost DECIMAL(10, 4) DEFAULT 0.0000,
    balance_after DECIMAL(10, 4) DEFAULT NULL,
    INDEX idx_accountcode (accountcode),
    INDEX idx_calldate (calldate)
) ENGINE=InnoDB;

INSERT IGNORE INTO accounts (accountcode, owner_name, balance) VALUES
('1001', 'Student A (Plny kredit)', 50.0000),
('1002', 'Student B (Nizky kredit - cutoff test)', 1.2000),
('1003', 'Student C (Nulovy kredit)', 0.0000);

INSERT IGNORE INTO tariff_rates (prefix, destination_name, rate_per_min, connection_fee, initial_sec, increment_sec) VALUES
('100',    'Interni sit VoIP (zdarma)',       0.0000, 0.0000,  1,  1),
('420',    'CR - Pevna sit',                  1.5000, 0.0000,  1,  1),
('4206',   'CR - Mobilni site (O2/T-Mobile)', 2.9000, 0.0000,  1,  1),
('4207',   'CR - Mobilni site (Vodafone/TM)', 2.9000, 0.0000,  1,  1),
('420900', 'CR - Premiova linka 900',        24.0000, 2.0000, 60, 60),
('421',    'Slovensko - Vsechny site',        4.5000, 0.0000, 60,  1),
('49',     'Nemecko - Vsechny site',          6.0000, 0.0000, 60,  1);