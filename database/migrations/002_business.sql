CREATE TABLE IF NOT EXISTS employees (
    id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    employee_code VARCHAR(16) NOT NULL UNIQUE,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(254) NOT NULL UNIQUE,
    department VARCHAR(60) NOT NULL,
    role ENUM('employee', 'admin') NOT NULL DEFAULT 'employee',
    manager_id INT UNSIGNED NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    demo_login_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    FOREIGN KEY (manager_id) REFERENCES employees (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS leave_balances (
    employee_id INT UNSIGNED NOT NULL,
    leave_type ENUM('casual', 'sick', 'earned') NOT NULL,
    leave_year SMALLINT UNSIGNED NOT NULL,
    total_days SMALLINT UNSIGNED NOT NULL,
    used_days SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    reserved_days SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    PRIMARY KEY (employee_id, leave_type, leave_year),
    FOREIGN KEY (employee_id) REFERENCES employees (id),
    CHECK (used_days + reserved_days <= total_days)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS leave_requests (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    employee_id INT UNSIGNED NOT NULL,
    leave_type ENUM('casual', 'sick', 'earned') NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    total_days SMALLINT UNSIGNED NOT NULL,
    reason VARCHAR(500) NOT NULL,
    status ENUM('pending', 'approved', 'rejected', 'cancelled') NOT NULL DEFAULT 'pending',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (employee_id) REFERENCES employees (id),
    INDEX ix_leave_employee_dates (employee_id, start_date, end_date),
    CHECK (start_date <= end_date),
    CHECK (total_days > 0)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS tickets (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    employee_id INT UNSIGNED NOT NULL,
    category ENUM('it', 'hr', 'operations') NOT NULL,
    priority ENUM('low', 'medium', 'high', 'urgent') NOT NULL,
    subject VARCHAR(120) NOT NULL,
    description VARCHAR(2000) NOT NULL,
    status ENUM('open', 'in_progress', 'resolved', 'closed') NOT NULL DEFAULT 'open',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (employee_id) REFERENCES employees (id),
    INDEX ix_tickets_employee (employee_id, id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS employee_sessions (
    token_hash BINARY(32) PRIMARY KEY,
    employee_id INT UNSIGNED NOT NULL,
    expires_at DATETIME NOT NULL,
    FOREIGN KEY (employee_id) REFERENCES employees (id),
    INDEX ix_sessions_employee_expiry (employee_id, expires_at)
) ENGINE=InnoDB;

UPDATE system_metadata SET meta_value = '2.0'
WHERE meta_key = 'schema_version' AND meta_value = '1.0';
