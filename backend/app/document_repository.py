from datetime import UTC, datetime

from sqlalchemy import Connection, bindparam, text

from app.document_schemas import DocumentInfo, DocumentVersion
from app.rag.chunking import Chunk


def create_document(db: Connection, name: str, actor_id: int) -> int:
    result = db.execute(text("""
        INSERT INTO documents (name, uploaded_by) VALUES (:name, :actor_id)
    """), {"name": name, "actor_id": actor_id})
    return result.lastrowid


def lock_document(db: Connection, document_id: int):
    return db.execute(text("""
        SELECT id, name, active_version_id FROM documents
        WHERE id = :id AND deleted_at IS NULL FOR UPDATE
    """), {"id": document_id}).mappings().one_or_none()


def create_version(
    db: Connection, document_id: int, filename: str, digest: str, size: int, uploaded_at: datetime,
) -> int:
    result = db.execute(text("""
        INSERT INTO document_versions (document_id, filename, sha256, size_bytes, uploaded_at)
        VALUES (:doc_id, :filename, :digest, :size, :uploaded_at)
    """), {
        "doc_id": document_id, "filename": filename, "digest": digest, "size": size,
        "uploaded_at": uploaded_at.replace(tzinfo=None),
    })
    return result.lastrowid


def public_version(row) -> DocumentVersion:
    return DocumentVersion.model_validate({**row, "uploaded_at": row.uploaded_at.replace(tzinfo=UTC)})


def document_info(db: Connection, document_id: int | None = None) -> list[DocumentInfo]:
    rows = db.execute(text("""
        SELECT d.id AS document_id, d.name, d.active_version_id, v.*
        FROM documents d
        JOIN document_versions v ON v.document_id = d.id
            AND (v.id = d.active_version_id OR v.id = (
                SELECT MAX(latest.id) FROM document_versions latest WHERE latest.document_id = d.id
            ))
        WHERE d.deleted_at IS NULL AND (:id IS NULL OR d.id = :id)
        ORDER BY d.id, v.id DESC
    """), {"id": document_id}).mappings()
    documents = {}
    for row in rows:
        version = public_version(row)
        if row.document_id not in documents:
            documents[row.document_id] = DocumentInfo(
                id=row.document_id, name=row.name, active_version=None, latest_version=version,
            )
        if row.id == row.active_version_id:
            documents[row.document_id].active_version = version
    return list(documents.values())


def add_chunks(db: Connection, version_id: int, chunks: list[Chunk]) -> None:
    db.execute(text("""
        INSERT INTO document_chunks
            (version_id, chunk_index, vector_id, page_number, section, line_start, line_end, passage)
        VALUES (:version, :position, :vector_id, :page, :section, :first_line, :last_line, :passage)
    """), [
        {
            "version": version_id, "position": index, "vector_id": f"{version_id}:{index}",
            "page": chunk.page_number, "section": chunk.section,
            "first_line": chunk.line_start, "last_line": chunk.line_end, "passage": chunk.text,
        }
        for index, chunk in enumerate(chunks)
    ])


def activate_version(
    db: Connection, document_id: int, version_id: int, previous: int | None, chunk_count: int,
) -> None:
    db.execute(text("""
        UPDATE document_versions SET status = 'ready', chunk_count = :count WHERE id = :version
    """), {"count": chunk_count, "version": version_id})
    db.execute(text("""
        UPDATE documents SET active_version_id = :version WHERE id = :document
    """), {"version": version_id, "document": document_id})
    if previous is not None:
        retire_version(db, previous)


def retire_version(db: Connection, version_id: int) -> None:
    db.execute(text("UPDATE document_versions SET status = 'retired' WHERE id = :id"), {"id": version_id})


def fail_version(db: Connection, version_id: int, message: str) -> bool:
    result = db.execute(text("""
        UPDATE document_versions SET status = 'failed', error = :message
        WHERE id = :id AND status = 'indexing'
    """), {"message": message, "id": version_id})
    return result.rowcount == 1


def delete_document(db: Connection, document_id: int, active_version_id: int | None) -> None:
    db.execute(text("""
        UPDATE documents SET deleted_at = UTC_TIMESTAMP(), active_version_id = NULL WHERE id = :id
    """), {"id": document_id})
    if active_version_id is not None:
        retire_version(db, active_version_id)


def active_versions(db: Connection) -> list[int]:
    return list(db.execute(text("""
        SELECT active_version_id FROM documents
        WHERE deleted_at IS NULL AND active_version_id IS NOT NULL
    """)).scalars())


def citation_rows(db: Connection, vector_ids: list[str]):
    if not vector_ids:
        return []
    query = text("""
        SELECT c.vector_id AS id, d.id AS document_id, d.name AS document_name,
            v.id AS version_id, v.filename, c.page_number, c.section, c.line_start, c.line_end, c.passage
        FROM document_chunks c
        JOIN document_versions v ON v.id = c.version_id
        JOIN documents d ON d.id = v.document_id AND d.active_version_id = v.id
        WHERE d.deleted_at IS NULL AND c.vector_id IN :ids
    """).bindparams(bindparam("ids", expanding=True))
    return db.execute(query, {"ids": vector_ids}).mappings().all()
