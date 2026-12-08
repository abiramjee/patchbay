import time

import pytest
from app.db import SessionToken, make_sessionmaker
from app.main import create_app
from fastapi.testclient import TestClient
from test_core import make_zip

HEADERS = {"X-Patchbay": "1"}
USER = {"email": "ada@example.com", "password": "correct-horse-battery"}


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTH_RATE_LIMIT", "100")
    return create_app(f"sqlite:///{tmp_path}/t.db", static_dir=str(tmp_path / "none"))


def client_for(app, email=USER["email"]):
    client = TestClient(app, headers=HEADERS)
    assert client.post("/api/auth/register", json={**USER, "email": email}).status_code == 201
    return client


def upload(client):
    archive = make_zip({"auth.py": "def verify_password(p):\n    return True\n",
                        "main.py": "import auth\n"})
    return client.post("/api/projects", data={"name": "demo"}, files={"archive": ("d.zip", archive)})


def test_register_login_logout(app):
    client = client_for(app)
    assert client.get("/api/me").json() == {"email": USER["email"]}
    cookie = client.cookies.get("patchbay_session")
    assert client.post("/api/auth/logout").status_code == 204
    client.cookies.set("patchbay_session", cookie)  # a replayed token must be dead
    assert client.get("/api/me").status_code == 401
    assert client.post("/api/auth/login", json={**USER, "password": "wrong-password!"}).status_code == 401
    assert client.post("/api/auth/login", json=USER).status_code == 200
    assert client.post("/api/auth/register", json=USER).status_code == 409


def test_session_cookie_flags_and_expiry(tmp_path):
    url = f"sqlite:///{tmp_path}/s.db"
    client = TestClient(create_app(url, static_dir="none"), headers=HEADERS)
    header = client.post("/api/auth/register", json=USER).headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=strict" in header
    with make_sessionmaker(url)() as session:
        record = session.query(SessionToken).one()
        assert client.cookies.get("patchbay_session") != record.token_hash
        record.expires_at = time.time() - 1
        session.commit()
    assert client.get("/api/me").status_code == 401


def test_validation_csrf_and_headers(app):
    client = TestClient(app, headers=HEADERS)
    assert client.post("/api/auth/register", json={**USER, "password": "short"}).status_code == 422
    assert client.post("/api/auth/register", json={**USER, "email": "nope"}).status_code == 422
    assert TestClient(app).post("/api/auth/register", json=USER).status_code == 403
    assert client.get("/api/health").headers["x-frame-options"] == "DENY"
    assert client.get("/api/projects").status_code == 401


def test_rate_limit_on_auth(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTH_RATE_LIMIT", "3")
    client = TestClient(create_app(f"sqlite:///{tmp_path}/r.db", static_dir="none"), headers=HEADERS)
    codes = [client.post("/api/auth/login", json=USER).status_code for _ in range(5)]
    assert codes == [401, 401, 401, 429, 429]


def test_project_lifecycle_search_ask_and_audit(app):
    client = client_for(app)
    created = upload(client)
    assert created.status_code == 201 and created.json()["edges"] == 1
    base = f"/api/projects/{created.json()['id']}"
    assert client.get(base).json()["edge_list"] == [{"source": "main.py", "target": "auth.py"}]
    assert client.get(f"{base}/search", params={"q": "password"}).json()["results"][0]["path"] == "auth.py"
    assert client.post(f"{base}/ask", json={"question": "password check?"}).json()["mode"] == "extractive"
    assert client.delete(base).status_code == 204
    assert client.get(base).status_code == 404
    assert [e["action"] for e in client.get("/api/activity").json()] == [
        "delete", "ask", "search", "index", "register"]


def test_users_cannot_reach_each_others_projects(app):
    owner, other = client_for(app), client_for(app, "eve@example.com")
    base = f"/api/projects/{upload(owner).json()['id']}"
    assert other.get(base).status_code == 404
    assert other.get(f"{base}/search", params={"q": "password"}).status_code == 404
    assert other.delete(base).status_code == 404
    assert other.get("/api/projects").json() == []
    assert owner.get(base).status_code == 200


def test_bad_upload_is_a_clean_error(app):
    client = client_for(app)
    response = client.post("/api/projects", data={"name": "x"}, files={"archive": ("x.zip", b"junk")})
    assert response.status_code == 422


def test_chunked_bodies_are_refused(app):
    client = TestClient(app, headers=HEADERS)
    response = client.post("/api/auth/login", content=iter([b"{}"]))
    assert response.status_code == 411


def test_oversized_repository_is_refused(app, monkeypatch):
    monkeypatch.setattr("app.main.MAX_CHUNKS", 1)
    assert upload(client_for(app)).status_code == 422
