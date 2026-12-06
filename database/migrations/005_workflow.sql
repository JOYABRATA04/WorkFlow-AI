CREATE TABLE IF NOT EXISTS workflow_actions (
    id CHAR(36) CHARACTER SET ascii PRIMARY KEY,
    employee_id INT UNSIGNED NOT NULL,
    conversation_id BIGINT UNSIGNED NOT NULL,
    user_message_id BIGINT UNSIGNED NOT NULL,
    kind ENUM('leave', 'ticket') NOT NULL,
    payload JSON NOT NULL,
    working_days SMALLINT UNSIGNED NULL,
    status ENUM('pending', 'confirmed', 'cancelled', 'expired', 'invalid') NOT NULL DEFAULT 'pending',
    expires_at DATETIME(6) NOT NULL,
    resolved_at DATETIME(6) NULL,
    result JSON NULL,
    error VARCHAR(255) NULL,
    FOREIGN KEY (employee_id) REFERENCES employees (id),
    FOREIGN KEY (conversation_id) REFERENCES conversations (id),
    FOREIGN KEY (user_message_id) REFERENCES chat_messages (id),
    INDEX ix_actions_conversation (conversation_id, user_message_id),
    CHECK ((kind = 'leave' AND working_days IS NOT NULL) OR (kind = 'ticket' AND working_days IS NULL)),
    CHECK ((status = 'confirmed' AND result IS NOT NULL) OR (status <> 'confirmed' AND result IS NULL))
) ENGINE=InnoDB;

UPDATE system_metadata SET meta_value = '5.0'
WHERE meta_key = 'schema_version' AND meta_value = '4.0';
