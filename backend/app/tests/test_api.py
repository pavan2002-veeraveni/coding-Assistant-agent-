"""FastAPI integration tests using the live PostgreSQL database."""

from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health_endpoint() -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["database"]["connected"] is True
    assert data["limits"]["max_patch_attempts"] == 6


def test_auth_project_repo_and_path_escape_api() -> None:
    email = f"tester_{uuid4().hex[:8]}@topic9.local"
    username = f"tester_{uuid4().hex[:8]}"
    reg = client.post("/api/v1/auth/register", json={"email": email, "username": username, "password": "StrongPassword123!"})
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == email

    proj = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": f"Billing Test {uuid4().hex[:6]}", "repo_name": "sample-python-repository"},
    )
    assert proj.status_code == 201
    project_id = proj.json()["id"]

    files = client.get(f"/api/v1/repositories/{project_id}/files", headers=headers)
    assert files.status_code == 200
    assert any(f["path"] == "src/billing/invoice.py" for f in files.json())

    search = client.post(f"/api/v1/repositories/{project_id}/search", headers=headers, json={"pattern": "def format_usd"})
    assert search.status_code == 200
    assert "currency.py" in search.json()["result"]

    escape = client.get(f"/api/v1/repositories/{project_id}/read", headers=headers, params={"path": "../../.env"})
    assert escape.status_code == 403
