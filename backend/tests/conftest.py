import os

# Variables d'environnement posées AVANT tout import de l'application
# (elles ont priorité sur backend/.env, ce qui isole les tests de votre config réelle).
os.environ["SECRET_KEY"] = "test-secret-key-only-for-pytest"
os.environ["GEMINI_API_KEY"] = "test-key"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["DEBUG"] = "false"
os.environ["RAG_N_RESULTS"] = "3"
os.environ["RAG_MAX_DISTANCE"] = "0.75"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.models  # noqa: E402,F401
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Place, User  # noqa: E402
from app.routers.chat import get_rag_service  # noqa: E402

SEED_PLACES = [
    dict(
        name="Bab Bou Jeloud", quartier="Talaa Kebira", category="monument",
        latitude=34.0617, longitude=-4.9834,
        opening_hours="Accès libre 24h/24.", entry_fee="Gratuit.",
        short_description="La Porte Bleue, édifiée en 1913.",
    ),
    dict(
        name="Tanneries Chouara", quartier="Chouara", category="artisanat",
        latitude=34.0661, longitude=-4.9711,
        opening_hours="Visites en journée ; le matin est le meilleur moment.",
        entry_fee="Pas de billet : un achat ou un pourboire est attendu.",
        short_description="Tanneries traditionnelles à ciel ouvert.",
    ),
    dict(
        name="Musée Batha", quartier="Batha", category="monument",
        latitude=34.0603, longitude=-4.9790,
        opening_hours="10h-18h, fermé le mardi.",
        entry_fee="60 MAD pour les visiteurs étrangers.",
        short_description="Palais du XIXe siècle devenu musée.",
    ),
]


@pytest.fixture()
def db_engine():
    """Base SQLite en mémoire, partagée par toutes les sessions d'un même test."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture()
def db_session(db_engine):
    Session = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = Session()
    yield session
    session.close()


@pytest.fixture()
def client(db_engine):
    TestingSession = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def seeded_places(db_session):
    places = [Place(**data) for data in SEED_PLACES]
    db_session.add_all(places)
    db_session.commit()
    return {p.name: p for p in places}


@pytest.fixture()
def user(db_session):
    """Utilisateur créé directement en base (pour les tests unitaires du service RAG)."""
    u = User(username="alice", email="alice@test.ma", password_hash="not-a-real-hash", preferred_language="fr")
    db_session.add(u)
    db_session.commit()
    return u


@pytest.fixture()
def other_user(db_session):
    u = User(username="bob", email="bob@test.ma", password_hash="not-a-real-hash", preferred_language="en")
    db_session.add(u)
    db_session.commit()
    return u


def register_user(client, username="alice", email=None, password="secret123", lang="fr"):
    response = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": email or f"{username}@test.ma",
            "password": password,
            "preferred_language": lang,
        },
    )
    assert response.status_code == 201, response.text
    data = response.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data["user"]


@pytest.fixture()
def auth_headers(client):
    headers, _ = register_user(client, "alice")
    return headers


@pytest.fixture()
def other_headers(client):
    headers, _ = register_user(client, "bob")
    return headers


@pytest.fixture()
def use_rag(client):
    """Remplace le service RAG réel (Gemini + Chroma) par un service construit avec des faux."""

    def _use(service):
        app.dependency_overrides[get_rag_service] = lambda: service
        return service

    return _use
