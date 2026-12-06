import logging
from datetime import UTC, datetime
from hashlib import sha256

from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app import document_repository as documents
from app.config import settings
from app.document_schemas import Citation, DocumentInfo
from app.rag.chunking import chunk_passages
from app.rag.document_index import DocumentIndex
from app.rag.embeddings import get_embedding_model
from app.rag.parsing import extract_passages, upload_filename
from app.services.errors import InvalidRequest, NotFound, RequestConflict, ServiceUnavailable

logger = logging.getLogger(__name__)


class DocumentService:
    def __init__(self, engine: Engine, index: DocumentIndex):
        self.engine = engine
        self.index = index

    def list_documents(self) -> list[DocumentInfo]:
        with self.engine.connect() as db:
            return documents.document_info(db)

    def ingest(
        self, actor_id: int, filename: str, content: bytes, document_id: int | None = None,
    ) -> DocumentInfo:
        filename = upload_filename(filename)
        passages = extract_passages(filename, content)
        digest = sha256(content).hexdigest()
        uploaded_at = datetime.now(UTC).replace(microsecond=0)
        try:
            with self.engine.begin() as db:
                if document_id is None:
                    document_id = documents.create_document(db, filename, actor_id)
                    name, previous = filename, None
                else:
                    doc = documents.lock_document(db, document_id)
                    if doc is None:
                        raise NotFound("Document not found.")
                    name, previous = doc.name, doc.active_version_id
                    current = documents.document_info(db, document_id)[0]
                    active = current.active_version
                    if active and active.sha256 == digest and active.filename == filename:
                        return current
                version = documents.create_version(db, document_id, filename, digest, len(content), uploaded_at)
        except IntegrityError as error:
            if error.orig.args[0] == 1062:
                raise RequestConflict("A document with this name already exists. Replace it by ID.") from error
            raise

        try:
            try:
                chunks = chunk_passages(passages, get_embedding_model().tokenizer)
                if not chunks:
                    raise InvalidRequest("No searchable text was found.")
                self.index.add(version, document_id, name, uploaded_at, chunks)
            except InvalidRequest:
                raise
            except Exception as error:
                logger.warning("Indexing version %s failed (%s)", version, type(error).__name__)
                raise ServiceUnavailable("The document index is unavailable. Retry the upload.") from error

            with self.engine.begin() as db:
                doc = documents.lock_document(db, document_id)
                if doc is None or doc.active_version_id != previous:
                    raise RequestConflict("The document changed during indexing. Refresh and retry.")
                documents.add_chunks(db, version, chunks)
                documents.activate_version(db, document_id, version, previous, len(chunks))
                result = documents.document_info(db, document_id)[0]
        except (InvalidRequest, RequestConflict, ServiceUnavailable, SQLAlchemyError) as error:
            message = "Could not save the document index." if isinstance(error, SQLAlchemyError) else str(error)
            self._fail_version(version, message)
            raise

        if previous is not None:
            self._remove_vectors(previous)
        return result

    def delete(self, document_id: int) -> None:
        with self.engine.begin() as db:
            doc = documents.lock_document(db, document_id)
            if doc is None:
                raise NotFound("Document not found.")
            documents.delete_document(db, document_id, doc.active_version_id)
        if doc.active_version_id is not None:
            self._remove_vectors(doc.active_version_id)

    def search(self, query: str, top_k: int = 5) -> list[Citation]:
        query = query.strip()
        if not query:
            raise InvalidRequest("Enter a knowledge-base search query.")
        with self.engine.connect() as db:
            versions = documents.active_versions(db)
        if not versions:
            return []
        try:
            distances = {
                vector_id: distance for vector_id, distance in self.index.candidates(query, versions, top_k)
                if distance <= settings.rag_max_distance
            }
        except Exception as error:
            logger.warning("Knowledge search failed (%s)", type(error).__name__)
            raise ServiceUnavailable("Knowledge search is currently unavailable.") from error
        with self.engine.connect() as db:
            rows = {row.id: row for row in documents.citation_rows(db, list(distances))}
        return [
            Citation.model_validate({**rows[vector_id], "distance": distance})
            for vector_id, distance in distances.items() if vector_id in rows
        ]

    def _fail_version(self, version: int, message: str) -> None:
        try:
            with self.engine.begin() as db:
                failed = documents.fail_version(db, version, message)
        except SQLAlchemyError:
            logger.warning("Could not record the failure for document version %s", version)
            return
        # Only remove a version that MySQL confirms never became active.
        if failed:
            self._remove_vectors(version)

    def _remove_vectors(self, version: int) -> None:
        try:
            self.index.delete(version)
        except Exception as error:
            logger.warning("Vector cleanup failed for version %s (%s)", version, type(error).__name__)
