CREATE DATABASE IF NOT EXISTS workflow_ai
    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

USE workflow_ai;

CREATE TABLE IF NOT EXISTS system_metadata (
    meta_key VARCHAR(100) PRIMARY KEY,
    meta_value VARCHAR(255) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO system_metadata (meta_key, meta_value)
VALUES ('schema_version', '1.0')
ON DUPLICATE KEY UPDATE meta_key = 'schema_version';
