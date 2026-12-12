# Centralise la configuration (lecture du .env : clé Gemini, SECRET_KEY, RAG_MAX_DISTANCE).

from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuration centralisée, chargée depuis les variables d'environnement / .env."""

    # Application
    APP_NAME: str = "FesGuide AI"
    DEBUG: bool = False

    # Base de données
    DATABASE_URL: str = "sqlite:///./fesguide.db"

    # JWT
    SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    # Gemini
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-flash-lite-latest"
    GEMINI_EMBEDDING_MODEL: str = "models/gemini-embedding-001"

    # ChromaDB
    CHROMA_PERSIST_DIR: str = "./chroma_db"
    CHROMA_COLLECTION: str = "fes_guide"

    # RAG
    RAG_N_RESULTS: int = 3
    RAG_MAX_DISTANCE: float = 0.75   # distance cosinus max acceptée (garde-fou anti-hors-sujet)
    CHUNK_SIZE: int = 500
    CHUNK_OVERLAP: int = 50

    # CORS
    CORS_ORIGINS: str = "*"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
