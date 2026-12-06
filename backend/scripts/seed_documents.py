from pathlib import Path

import httpx

POLICIES = Path(__file__).resolve().parents[2] / "sample_documents"


def main() -> None:
    with httpx.Client(base_url="http://127.0.0.1:8000/api/v1", timeout=60) as api:
        login = api.post("/auth/demo-login", json={"employee_code": "EMP005"}).raise_for_status()
        api.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
        try:
            existing = {
                document["name"]: document for document in api.get("/documents").raise_for_status().json()
            }
            for path in sorted(POLICIES.glob("*.md")):
                document = existing.get(path.name)
                if document and document["active_version"]:
                    print(f"Already indexed: {path.name}")
                    continue
                with path.open("rb") as source:
                    files = {"file": (path.name, source, "text/markdown")}
                    if document:
                        response = api.put(f"/documents/{document['id']}", files=files)
                    else:
                        response = api.post("/documents", files=files)
                if response.is_error:
                    raise SystemExit(f"{path.name}: HTTP {response.status_code} {response.text}")
                print(f"Indexed {path.name}: {response.json()['active_version']['chunk_count']} chunks")
        finally:
            api.delete("/auth/session").raise_for_status()


if __name__ == "__main__":
    main()
