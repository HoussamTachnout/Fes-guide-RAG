from datetime import timedelta

from jose import jwt

from app.auth.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models import User
from tests.conftest import register_user


# ---------- Sécurité (unitaire) ----------
def test_password_hash_and_verify():
    hashed = hash_password("secret123")
    assert hashed != "secret123"
    assert verify_password("secret123", hashed)
    assert not verify_password("mauvais", hashed)


def test_token_roundtrip():
    token = create_access_token(42)
    assert decode_access_token(token) == 42


def test_expired_token_is_rejected():
    token = create_access_token(42, expires_delta=timedelta(seconds=-5))
    assert decode_access_token(token) is None


def test_garbage_token_is_rejected():
    assert decode_access_token("pas.un.jwt") is None


# ---------- Inscription ----------
def test_register_success(client, db_session):
    response = client.post(
        "/api/auth/register",
        json={"username": "houssam", "email": "H@Test.ma", "password": "secret123", "preferred_language": "darija"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["username"] == "houssam"
    assert body["user"]["preferred_language"] == "darija"
    assert "password" not in body["user"] and "password_hash" not in body["user"]

    stored = db_session.query(User).filter_by(username="houssam").one()
    assert stored.password_hash != "secret123"
    assert stored.email == "h@test.ma"  # e-mail normalisé en minuscules


def test_register_duplicate_username(client):
    register_user(client, "alice")
    response = client.post(
        "/api/auth/register",
        json={"username": "alice", "email": "autre@test.ma", "password": "secret123"},
    )
    assert response.status_code == 409


def test_register_duplicate_email_case_insensitive(client):
    register_user(client, "alice", email="alice@test.ma")
    response = client.post(
        "/api/auth/register",
        json={"username": "alice2", "email": "ALICE@test.ma", "password": "secret123"},
    )
    assert response.status_code == 409


def test_register_validation_errors(client):
    base = {"username": "valid", "email": "valid@test.ma", "password": "secret123"}
    assert client.post("/api/auth/register", json={**base, "password": "123"}).status_code == 422
    assert client.post("/api/auth/register", json={**base, "password": "x" * 73}).status_code == 422
    assert client.post("/api/auth/register", json={**base, "email": "pas-un-email"}).status_code == 422
    assert client.post("/api/auth/register", json={**base, "username": "ab"}).status_code == 422
    assert client.post("/api/auth/register", json={**base, "preferred_language": "es"}).status_code == 422


# ---------- Connexion ----------
def test_login_with_username_and_email(client):
    register_user(client, "alice", email="alice@test.ma")
    by_username = client.post("/api/auth/login", json={"username": "alice", "password": "secret123"})
    by_email = client.post("/api/auth/login", json={"username": "alice@test.ma", "password": "secret123"})
    assert by_username.status_code == 200
    assert by_email.status_code == 200
    assert by_username.json()["user"]["username"] == "alice"


def test_login_wrong_password_or_unknown_user(client):
    register_user(client, "alice")
    assert client.post("/api/auth/login", json={"username": "alice", "password": "faux"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "inconnu", "password": "secret123"}).status_code == 401


# ---------- Route protégée /me ----------
def test_me_requires_valid_token(client, auth_headers):
    ok = client.get("/api/auth/me", headers=auth_headers)
    assert ok.status_code == 200
    assert ok.json()["username"] == "alice"

    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer nimporte.quoi"}).status_code == 401


def test_token_signed_with_wrong_secret_is_rejected(client, auth_headers):
    forged = jwt.encode({"sub": "1"}, "une-autre-cle-secrete", algorithm="HS256")
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401


def test_health_endpoint(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
