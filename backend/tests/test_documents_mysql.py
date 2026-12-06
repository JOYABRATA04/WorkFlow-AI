import os

import chromadb
import pytest
from chromadb.config import Settings as ChromaSettings
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.rag.document_index import DocumentIndex
from app.rag.vector_store import COSINE_CONFIG
from app.routes import business, documents
from app.services.documents import DocumentService

pytestmark = pytest.mark.skipif(
    os.getenv("WORKFLOW_RUN_MYSQL_TESTS") != "1",
    reason="Requires the dedicated MySQL workflow_ai_test database.",
)

POLICY = "Eligible employees may work remotely two days per week with manager approval."
QUERY = "How many days per week can I work remotely?"
SEARCH = "/api/v1/knowledge/search"
DOCUMENTS = "/api/v1/documents"


@pytest.fixture
def test_api(db_engine, tmp_path, monkeypatch):
    client = chromadb.PersistentClient(
        path=str(tmp_path / "chroma"), settings=ChromaSettings(anonymized_telemetry=False),
    )
    collection = client.create_collection(
        "test_knowledge", embedding_function=None, configuration=COSINE_CONFIG,
    )
    index = DocumentIndex(lambda: collection)
    monkeypatch.setattr(settings, "demo_login_enabled", True)
    monkeypatch.setitem(app.dependency_overrides, business.business_engine, lambda: db_engine)
    monkeypatch.setitem(app.dependency_overrides, documents.document_service, lambda: DocumentService(db_engine, index))
    with TestClient(app) as api:
        yield api, index


def login(api, employee):
    response = api.post("/api/v1/auth/demo-login", json={"employee_code": employee})
    return {"Authorization": f"Bearer {response.raise_for_status().json()['access_token']}"}


def file(text):
    return {"file": ("remote.md", f"# Remote work\n\n## Weekly allowance\n\n{text}".encode())}


def search(api, headers, query=QUERY):
    return api.get(SEARCH, headers=headers, params={"query": query}).raise_for_status().json()["citations"]


def test_upload_replace_delete_and_citations_without_restart(test_api):
    api, index = test_api
    admin, employee = login(api, "EMP005"), login(api, "EMP001")
    assert api.get(SEARCH, params={"query": QUERY}).status_code == 401
    assert api.get(DOCUMENTS, headers=employee).status_code == 403
    assert api.post(DOCUMENTS, headers=employee, files=file(POLICY)).status_code == 403
    assert search(api, employee) == []

    upload = api.post(DOCUMENTS, headers=admin, files=file(POLICY))
    assert upload.status_code == 201, upload.text
    doc = upload.json()
    version = doc["active_version"]["id"]
    assert doc["active_version"]["chunk_count"] == 1
    assert api.post(DOCUMENTS, headers=admin, files=file(POLICY)).status_code == 409
    [citation] = search(api, employee)
    assert (citation["passage"], citation["section"], citation["line_start"]) == (
        POLICY, "Remote work / Weekly allowance", 5,
    )
    assert (citation["filename"], citation["version_id"], citation["id"]) == ("remote.md", version, f"{version}:0")
    assert search(api, employee, "What is the childcare subsidy?") == []

    url = f"{DOCUMENTS}/{doc['id']}"
    assert api.put(url, headers=employee, files=file(POLICY)).status_code == 403
    assert api.put(url, headers=admin, files=file(POLICY)).json()["active_version"]["id"] == version
    replacement = POLICY.replace("two days", "four days")
    assert api.put(url, headers=admin, files=file(replacement)).status_code == 200
    [citation] = search(api, employee)
    assert citation["passage"] == replacement
    assert citation["version_id"] != version
    assert index.collection().count() == 1

    assert api.delete(url, headers=employee).status_code == 403
    assert api.delete(url, headers=admin).status_code == 204
    assert search(api, employee) == []
    assert api.get(DOCUMENTS, headers=admin).json() == []
    assert index.collection().count() == 0
    assert api.delete(url, headers=admin).status_code == 404


def test_failed_replacement_keeps_active_version(test_api, monkeypatch):
    api, index = test_api
    admin = login(api, "EMP005")
    doc = api.post(DOCUMENTS, headers=admin, files=file(POLICY)).raise_for_status().json()
    add = index.add

    def fail_after_write(*args):
        add(*args)
        raise RuntimeError("simulated indexing failure after partial write")

    monkeypatch.setattr(index, "add", fail_after_write)
    url = f"{DOCUMENTS}/{doc['id']}"
    response = api.put(url, headers=admin, files=file(POLICY.replace("two", "four")))
    assert response.status_code == 503
    [status] = api.get(DOCUMENTS, headers=admin).json()
    assert status["active_version"]["id"] == doc["active_version"]["id"]
    assert status["latest_version"]["status"] == "failed"
    [citation] = search(api, admin)
    assert citation["passage"] == POLICY
    assert index.collection().count() == 1


def test_deleted_vectors_are_ineligible_when_cleanup_fails(test_api, monkeypatch):
    api, index = test_api
    admin = login(api, "EMP005")
    remote = api.post(DOCUMENTS, headers=admin, files=file(POLICY)).raise_for_status().json()
    response = api.post(DOCUMENTS, headers=admin, files={
        "file": ("travel.txt", b"The company hotel reimbursement limit is 3500 rupees per night."),
    })
    assert response.status_code == 201

    def fail_delete(_version):
        raise RuntimeError("simulated vector cleanup failure")

    monkeypatch.setattr(index, "delete", fail_delete)
    assert api.delete(f"{DOCUMENTS}/{remote['id']}", headers=admin).status_code == 204
    assert index.collection().count() == 2
    assert search(api, admin) == []
    assert search(api, admin, "What is the hotel reimbursement limit?")[0]["filename"] == "travel.txt"


def test_concurrent_replacements_cannot_overwrite_a_newer_version(test_api, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    api, index = test_api
    admin = login(api, "EMP005")
    doc = api.post(DOCUMENTS, headers=admin, files=file(POLICY)).raise_for_status().json()
    url = f"{DOCUMENTS}/{doc['id']}"
    add = index.add
    waiting = Event()
    resume = Event()

    def delay_first(version, document_id, name, uploaded_at, chunks):
        if "three days" in chunks[0].text:
            waiting.set()
            assert resume.wait(timeout=15)
        add(version, document_id, name, uploaded_at, chunks)

    monkeypatch.setattr(index, "add", delay_first)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(api.put, url, headers=admin, files=file(POLICY.replace("two", "three")))
        try:
            assert waiting.wait(timeout=15)
            second = api.put(url, headers=admin, files=file(POLICY.replace("two", "four")))
            assert second.status_code == 200, second.text
        finally:
            resume.set()
        assert first.result(timeout=15).status_code == 409

    [citation] = search(api, admin)
    assert "four days" in citation["passage"]
    assert index.collection().count() == 1
