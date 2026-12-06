CREATE TABLE IF NOT EXISTS documents (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(180) NOT NULL,
    active_version_id BIGINT UNSIGNED NULL,
    uploaded_by INT UNSIGNED NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted_at DATETIME NULL,
    live_name VARCHAR(180) GENERATED ALWAYS AS (
        CASE WHEN deleted_at IS NULL THEN name END
    ) STORED UNIQUE,
    FOREIGN KEY (uploaded_by) REFERENCES employees (id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS document_versions (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    document_id BIGINT UNSIGNED NOT NULL,
    filename VARCHAR(180) NOT NULL,
    sha256 CHAR(64) NOT NULL,
    size_bytes INT UNSIGNED NOT NULL,
    status ENUM('indexing', 'ready', 'failed', 'retired') NOT NULL DEFAULT 'indexing',
    chunk_count INT UNSIGNED NOT NULL DEFAULT 0,
    error VARCHAR(255) NULL,
    uploaded_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (document_id) REFERENCES documents (id),
    INDEX ix_versions_document (document_id, id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS document_chunks (
    version_id BIGINT UNSIGNED NOT NULL,
    chunk_index INT UNSIGNED NOT NULL,
    vector_id VARCHAR(48) NOT NULL UNIQUE,
    page_number SMALLINT UNSIGNED NULL,
    section VARCHAR(255) NULL,
    line_start INT UNSIGNED NULL,
    line_end INT UNSIGNED NULL,
    passage TEXT NOT NULL,
    PRIMARY KEY (version_id, chunk_index),
    FOREIGN KEY (version_id) REFERENCES document_versions (id)
) ENGINE=InnoDB;

UPDATE system_metadata SET meta_value = '3.0'
WHERE meta_key = 'schema_version' AND meta_value = '2.0';
