import json
from pathlib import Path

import pytest

from scripts.ingest import chunk_text

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
PLACES = json.loads((DATA_DIR / "fes_places.json").read_text(encoding="utf-8"))
CATEGORIES = {"monument", "artisanat", "gastronomie", "pratique"}
REQUIRED_FIELDS = {"name", "quartier", "category", "opening_hours", "entry_fee", "short_description", "doc_file"}


# ---------- chunk_text ----------
def test_chunk_text_empty_and_short():
    assert chunk_text("") == []
    assert chunk_text("  Court texte.  ") == ["Court texte."]


def test_chunk_text_respects_size_and_overlap():
    text = " ".join(f"Phrase numéro {i} sur la ville de Fès, ses médersas et ses souks." for i in range(60))
    chunks = chunk_text(text, chunk_size=500, overlap=50)

    assert len(chunks) > 3
    assert all(0 < len(c) <= 500 for c in chunks)
    for previous, following in zip(chunks, chunks[1:]):
        assert following[:15] in previous[-80:]  # chevauchement présent


def test_chunk_text_rejects_invalid_overlap():
    with pytest.raises(ValueError):
        chunk_text("texte", chunk_size=100, overlap=100)


# ---------- Intégrité du dataset ----------
def test_dataset_has_15_unique_places():
    assert len(PLACES) == 15
    assert len({p["name"] for p in PLACES}) == 15


@pytest.mark.parametrize("place", PLACES, ids=lambda p: p["name"])
def test_place_entry_is_valid(place):
    assert REQUIRED_FIELDS <= place.keys()
    assert place["category"] in CATEGORIES
    for field in ("latitude", "longitude"):
        assert field in place
    if place["latitude"] is not None:
        assert 33.5 < place["latitude"] < 34.5
        assert -5.5 < place["longitude"] < -4.5
    assert (DATA_DIR / "docs" / place["doc_file"]).exists()


@pytest.mark.parametrize("place", PLACES, ids=lambda p: p["name"])
def test_each_doc_produces_valid_chunks(place):
    text = (DATA_DIR / "docs" / place["doc_file"]).read_text(encoding="utf-8")
    chunks = chunk_text(text, 500, 50)
    assert chunks
    assert all(len(c) <= 500 for c in chunks)
