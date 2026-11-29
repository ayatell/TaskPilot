import uuid

from fastapi.testclient import TestClient

from app.main import app


from sqlalchemy import update
from app.db.session import SessionLocal
from app.models import User

def _user(client):
    email = f"{uuid.uuid4().hex[:10]}@gmail.com"   # a real domain, because of the MX check
    client.post("/auth/register", json={"email": email, "password": "password123", "lang": "en"})
    with SessionLocal() as db:
        db.execute(update(User).where(User.email == email).values(email_verified=True))
        db.commit()
    r = client.post("/auth/login", data={"username": email, "password": "password123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_user_cannot_access_other_users_task():
    with TestClient(app) as client:
        a, b = _user(client), _user(client)
        task = client.post("/tasks", json={"title": "secret"}, headers=a).json()

        assert client.get(f"/tasks/{task['id']}", headers=b).status_code == 404
        assert client.patch(f"/tasks/{task['id']}", json={"title": "x"}, headers=b).status_code == 404
        assert client.delete(f"/tasks/{task['id']}", headers=b).status_code == 404
        assert client.get("/tasks", headers=b).json() == []
        assert client.get(f"/tasks/{task['id']}", headers=a).status_code == 200


def test_requires_authentication():
    with TestClient(app) as client:
        assert client.get("/tasks").status_code == 401
        assert client.get("/dashboard").status_code == 401

def test_documents_are_isolated():
    with TestClient(app) as client:
        a, b = _user(client), _user(client)
        conv = client.post("/conversations", json={"title": "c"}, headers=a).json()
        client.post(
            "/documents",
            data={"conversation_id": conv["id"]},
            files={"file": ("note.txt", b"Networks course: TCP uses a three-way handshake.")},
            headers=a,
        )
        assert len(client.get(f"/documents?conversation_id={conv['id']}", headers=a).json()) == 1
        assert client.get("/documents", headers=b).json() == []
        # another conversation of the same user sees nothing
        other = client.post("/conversations", json={"title": "d"}, headers=a).json()
        assert client.get(f"/documents?conversation_id={other['id']}", headers=a).json() == []

def test_email_verification_flow(monkeypatch):
    sent = {}
    monkeypatch.setattr("app.services.email_verification.send_code_email",
                        lambda to, code, lang: sent.update(code=code))
    email = f"{uuid.uuid4().hex[:10]}@gmail.com"
    with TestClient(app) as c:
        c.post("/auth/register", json={"email": email, "password": "password123"})
        assert c.post("/auth/login", data={"username": email, "password": "password123"}).status_code == 403
        assert c.post("/auth/verify-email", json={"email": email, "code": "000000"}).status_code == 400
        r = c.post("/auth/verify-email", json={"email": email, "code": sent["code"]})
        assert r.status_code == 200 and "access_token" in r.json()