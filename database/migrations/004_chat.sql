CREATE TABLE IF NOT EXISTS conversations (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    employee_id INT UNSIGNED NOT NULL,
    title VARCHAR(120) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (employee_id) REFERENCES employees (id),
    INDEX ix_conversation_employee (employee_id, updated_at, id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS chat_messages (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    conversation_id BIGINT UNSIGNED NOT NULL,
    role ENUM('user', 'assistant') NOT NULL,
    status ENUM('processing', 'complete', 'failed') NOT NULL,
    content TEXT NOT NULL,
    result JSON NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (conversation_id) REFERENCES conversations (id),
    INDEX ix_chat_conversation (conversation_id, id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS tool_call_logs (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_message_id BIGINT UNSIGNED NOT NULL,
    tool_name VARCHAR(64) NOT NULL,
    status ENUM('succeeded', 'rejected', 'error') NOT NULL,
    arguments JSON NOT NULL,
    output JSON NOT NULL,
    created_at TIMESTAMP(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    FOREIGN KEY (user_message_id) REFERENCES chat_messages (id),
    INDEX ix_tool_calls_message (user_message_id, id)
) ENGINE=InnoDB;

UPDATE system_metadata SET meta_value = '4.0'
WHERE meta_key = 'schema_version' AND meta_value = '3.0';
