# Point d'entrée de l'application FastAPI. Il crée le serveur, configure CORS (pour autoriser le mobile) et 
# branche tous les routers

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import app.models  # noqa: F401  (enregistre les modèles dans Base.metadata)
from app.config import settings
from app.database import Base, engine
from app.routers import auth, chat, favorites, places


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title=settings.APP_NAME,
    description="Guide touristique et culturel intelligent de Fès (RAG + Gemini + ChromaDB).",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=False,  # le JWT passe par l'en-tête Authorization, pas par des cookies
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(places.router)
app.include_router(favorites.router)


@app.get("/", tags=["Health"])
def health():
    return {"status": "ok", "app": settings.APP_NAME}
