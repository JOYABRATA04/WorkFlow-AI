from typing import Annotated

from fastapi import APIRouter, Depends, File, Path, Query, UploadFile
from sqlalchemy.engine import RowMapping

from app.document_schemas import DocumentInfo, SearchResults
from app.rag.document_index import DocumentIndex
from app.rag.parsing import MAX_FILE_SIZE, upload_filename
from app.routes.business import Database, EmployeeID, active_employee
from app.services.documents import DocumentService
from app.services.errors import Forbidden, InvalidRequest

router = APIRouter(prefix="/api/v1", tags=["Knowledge base"])


def admin_id(employee: Annotated[RowMapping, Depends(active_employee)]) -> int:
    if employee.role != "admin":
        raise Forbidden("Only admins can manage documents.")
    return employee.id


def document_service(db: Database) -> DocumentService:
    return DocumentService(db, DocumentIndex())


AdminID = Annotated[int, Depends(admin_id)]
Documents = Annotated[DocumentService, Depends(document_service)]
DocumentID = Annotated[int, Path(gt=0)]
DocumentFile = Annotated[UploadFile, File()]


@router.get("/documents")
def list_documents(_admin_id: AdminID, service: Documents) -> list[DocumentInfo]:
    return service.list_documents()


@router.post("/documents", status_code=201)
def upload_document(admin: AdminID, service: Documents, file: DocumentFile) -> DocumentInfo:
    name, content = read_upload(file)
    return service.ingest(admin, name, content)


@router.put("/documents/{document_id}")
def replace_document(document_id: DocumentID, admin: AdminID, service: Documents, file: DocumentFile) -> DocumentInfo:
    name, content = read_upload(file)
    return service.ingest(admin, name, content, document_id)


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: DocumentID, _admin_id: AdminID, service: Documents) -> None:
    service.delete(document_id)


@router.get("/knowledge/search")
def search_knowledge(
    _employee_id: EmployeeID, service: Documents, query: Annotated[str, Query(min_length=1, max_length=500)],
    top_k: Annotated[int, Query(ge=1, le=10)] = 5,
) -> SearchResults:
    return SearchResults(citations=service.search(query, top_k))


def read_upload(file: UploadFile) -> tuple[str, bytes]:
    name = upload_filename(file.filename)
    if file.size is not None and file.size > MAX_FILE_SIZE:
        raise InvalidRequest("Upload a file no larger than 5 MiB.")
    return name, file.file.read(MAX_FILE_SIZE + 1)
