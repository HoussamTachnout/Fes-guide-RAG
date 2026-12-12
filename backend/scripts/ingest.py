"""
Script d'ingestion FèsGuide AI.

1. Peuple la table `places` (SQL) depuis data/fes_places.json (idempotent).
2. Découpe les fiches data/docs/*.md en chunks (~500 caractères, 50 de chevauchement).
3. Calcule les embeddings Gemini (task_type RETRIEVAL_DOCUMENT) et les stocke dans ChromaDB.

Usage (depuis le dossier backend/) :
    python -m scripts.ingest
    python -m scripts.ingest --reset                       # vide la collection avant
    python -m scripts.ingest --query "Quand visiter les tanneries ?"   # test de recherche
"""
import argparse
import json
import logging
import os
import re
import sys
from pathlib import Path
from typing import Dict, List

BACKEND_DIR = Path(__file__).resolve().parent.parent
os.chdir(BACKEND_DIR)  # chemins relatifs (.env, SQLite, chroma_db) cohérents quel que soit le lancement
sys.path.insert(0, str(BACKEND_DIR))

import chromadb  # noqa: E402

import app.models  # noqa: E402,F401
from app.config import settings  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.models import Place  # noqa: E402
from app.services.gemini_client import GeminiClient, get_gemini_client  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("ingest")

DATA_DIR = BACKEND_DIR / "data"
PLACES_FILE = DATA_DIR / "fes_places.json"
DOCS_DIR = DATA_DIR / "docs"


# --------------------------------------------------------------------------- #
# Chunking
# --------------------------------------------------------------------------- #
def chunk_text(text: str, chunk_size: int = 500, overlap: int = 50) -> List[str]:
    """Découpe `text` en chunks d'au plus `chunk_size` caractères avec `overlap` de chevauchement.

    La coupe est ramenée à la fin de phrase / ligne la plus proche quand c'est possible,
    pour éviter de couper un mot ou une phrase au milieu.
    """
    if overlap >= chunk_size:
        raise ValueError("overlap doit être strictement inférieur à chunk_size")

    text = re.sub(r"\n{3,}", "\n\n", text.strip())
    chunks: List[str] = []
    start, n = 0, len(text)

    while start < n:
        end = min(start + chunk_size, n)
        if end < n:
            window = text[start:end]
            cut = max(window.rfind("\n"), window.rfind(". "), window.rfind("! "), window.rfind("? "))
            if cut > chunk_size * 0.6:
                end = start + cut + 1
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= n:
            break
        start = max(end - overlap, start + 1)

    return chunks


# --------------------------------------------------------------------------- #
# Base relationnelle
# --------------------------------------------------------------------------- #
def seed_places(entries: List[dict]) -> List[Dict]:
    """Crée ou met à jour les lieux (clé : nom). Retourne les infos nécessaires à l'indexation."""
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    results: List[Dict] = []
    try:
        for entry in entries:
            place = session.query(Place).filter(Place.name == entry["name"]).first()
            if place is None:
                place = Place(name=entry["name"])
                session.add(place)
            place.quartier = entry["quartier"]
            place.category = entry["category"]
            place.latitude = entry.get("latitude")
            place.longitude = entry.get("longitude")
            place.opening_hours = entry.get("opening_hours")
            place.entry_fee = entry.get("entry_fee")
            place.short_description = entry["short_description"]
            session.flush()  # génère l'id
            results.append(
                {
                    "place_id": place.id,
                    "place_name": place.name,
                    "quartier": place.quartier,
                    "category": place.category,
                    "doc_file": entry["doc_file"],
                }
            )
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
    logger.info("%d lieux enregistrés dans la base relationnelle.", len(results))
    return results


# --------------------------------------------------------------------------- #
# ChromaDB
# --------------------------------------------------------------------------- #
def get_chroma_collection(reset: bool = False):
    persist_dir = Path(settings.CHROMA_PERSIST_DIR)
    if not persist_dir.is_absolute():
        persist_dir = BACKEND_DIR / persist_dir
    client = chromadb.PersistentClient(path=str(persist_dir))
    if reset:
        try:
            client.delete_collection(settings.CHROMA_COLLECTION)
            logger.info("Collection Chroma '%s' supprimée.", settings.CHROMA_COLLECTION)
        except Exception:
            pass  # la collection n'existait pas encore
    return client.get_or_create_collection(
        name=settings.CHROMA_COLLECTION,
        metadata={"hnsw:space": "cosine"},
        embedding_function=None,  # on fournit nous-mêmes les embeddings Gemini
    )


def index_place(collection, gemini: GeminiClient, info: Dict) -> int:
    doc_path = DOCS_DIR / info["doc_file"]
    if not doc_path.exists():
        raise FileNotFoundError(f"Fiche introuvable : {doc_path}")

    chunks = chunk_text(doc_path.read_text(encoding="utf-8"), settings.CHUNK_SIZE, settings.CHUNK_OVERLAP)
    if not chunks:
        logger.warning("Fiche vide : %s", doc_path.name)
        return 0

    # Le nom du lieu est ajouté au texte embarqué pour améliorer la recherche ;
    # le document stocké dans Chroma reste le chunk brut.
    texts_to_embed = [f"{info['place_name']} ({info['quartier']}) : {c}" for c in chunks]
    embeddings = gemini.embed_documents(texts_to_embed)

    metadatas = [
        {
            "place_id": info["place_id"],
            "place_name": info["place_name"],
            "quartier": info["quartier"],
            "category": info["category"],
            "chunk_index": i,
        }
        for i in range(len(chunks))
    ]
    ids = [f"place{info['place_id']}-chunk{i}" for i in range(len(chunks))]

    # Idempotence : on remplace les anciens chunks du lieu
    collection.delete(where={"place_id": info["place_id"]})
    collection.add(ids=ids, embeddings=embeddings, documents=chunks, metadatas=metadatas)
    logger.info("  %-45s -> %d chunks", info["place_name"], len(chunks))
    return len(chunks)


def smoke_test(collection, gemini: GeminiClient, question: str) -> None:
    result = collection.query(query_embeddings=[gemini.embed_query(question)], n_results=3)
    print(f"\nRecherche : {question}")
    for doc, meta, dist in zip(result["documents"][0], result["metadatas"][0], result["distances"][0]):
        print(f"- [{meta['place_name']}] (distance {dist:.3f}) {doc[:110]}...")


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main() -> None:
    parser = argparse.ArgumentParser(description="Ingestion FèsGuide AI (SQL + ChromaDB)")
    parser.add_argument("--reset", action="store_true", help="Vide la collection Chroma avant l'ingestion")
    parser.add_argument("--query", type=str, help="Question de test exécutée après l'ingestion")
    args = parser.parse_args()

    if not settings.GEMINI_API_KEY:
        sys.exit("GEMINI_API_KEY manquante : renseignez-la dans backend/.env")

    entries = json.loads(PLACES_FILE.read_text(encoding="utf-8"))
    places_info = seed_places(entries)

    gemini = get_gemini_client()
    collection = get_chroma_collection(reset=args.reset)

    logger.info("Indexation des fiches dans ChromaDB...")
    total_chunks = sum(index_place(collection, gemini, info) for info in places_info)
    logger.info("Terminé : %d lieux, %d chunks dans la collection '%s'.",
                len(places_info), total_chunks, settings.CHROMA_COLLECTION)

    if args.query:
        smoke_test(collection, gemini, args.query)


if __name__ == "__main__":
    main()
