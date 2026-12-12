import json

import pytest

from app.models import Conversation, Message, SenderType
from app.services.rag_service import (
    NO_INFO_MESSAGES,
    AIServiceError,
    ConversationNotFoundError,
    RAGService,
)
from tests.fakes import FakeCollection, FakeGemini, make_hit


def make_service(hits=None, answer="Réponse simulée.", fail=False, count=None):
    gemini = FakeGemini(answer=answer, fail=fail)
    collection = FakeCollection(hits, count=count)
    return RAGService(gemini=gemini, collection=collection), gemini, collection


# ---------- Filtres Chroma ----------
@pytest.mark.parametrize(
    "quartier, category, expected",
    [
        (None, None, None),
        ("Batha", None, {"quartier": "Batha"}),
        (None, "monument", {"category": "monument"}),
        ("Batha", "monument", {"$and": [{"quartier": "Batha"}, {"category": "monument"}]}),
    ],
)
def test_build_where(quartier, category, expected):
    assert RAGService._build_where(quartier, category) == expected


# ---------- Retrieval ----------
def test_retrieve_embeds_query_and_passes_filters(db_session, seeded_places):
    batha = seeded_places["Musée Batha"]
    service, gemini, collection = make_service([make_hit(batha)])

    chunks = service.retrieve("Tarif du musée ?", quartier="Batha", category="monument")

    assert gemini.embedded_queries == ["Tarif du musée ?"]
    assert collection.last_kwargs["query_embeddings"] == [[0.1, 0.2, 0.3]]
    assert collection.last_kwargs["n_results"] == 3
    assert collection.last_kwargs["where"] == {"$and": [{"quartier": "Batha"}, {"category": "monument"}]}
    assert len(chunks) == 1 and chunks[0].place_name == "Musée Batha"


def test_retrieve_without_filters_sends_no_where(seeded_places):
    service, _, collection = make_service([make_hit(seeded_places["Musée Batha"])])
    service.retrieve("Question")
    assert "where" not in collection.last_kwargs


def test_retrieve_drops_chunks_beyond_distance_threshold(seeded_places):
    batha = seeded_places["Musée Batha"]
    service, _, _ = make_service([make_hit(batha, distance=0.3), make_hit(batha, distance=0.95)])
    assert len(service.retrieve("Question")) == 1


def test_retrieve_on_empty_collection_skips_embedding():
    service, gemini, collection = make_service(hits=[], count=0)
    assert service.retrieve("Question") == []
    assert gemini.embedded_queries == []
    assert collection.query_calls == 0


# ---------- Pipeline complet ----------
def test_ask_builds_strict_prompt_with_sql_data(db_session, user, seeded_places):
    batha = seeded_places["Musée Batha"]
    service, gemini, _ = make_service(
        [make_hit(batha, "Le palais Dar Batha est devenu musée en 1915.")], answer="Le tarif est de 60 MAD."
    )

    response = service.ask(db_session, user, "Quel est le tarif du musée Batha ?")

    assert response.answer == "Le tarif est de 60 MAD."
    prompt = gemini.prompts[0]
    assert "Le palais Dar Batha est devenu musée en 1915." in prompt
    # Horaires et tarifs exacts issus de la table SQL, pas des chunks
    assert "10h-18h, fermé le mardi." in prompt
    assert "60 MAD pour les visiteurs étrangers." in prompt
    assert "QUESTION : Quel est le tarif du musée Batha ?" in prompt
    system = gemini.system_instructions[0]
    assert "UNIQUEMENT" in system and "français" in system


def test_ask_deduplicates_sources(db_session, user, seeded_places):
    batha = seeded_places["Musée Batha"]
    chouara = seeded_places["Tanneries Chouara"]
    service, _, _ = make_service([make_hit(batha), make_hit(batha), make_hit(chouara)])

    response = service.ask(db_session, user, "Que visiter ?")

    assert [s.place_name for s in response.sources] == ["Musée Batha", "Tanneries Chouara"]


def test_ask_persists_conversation_and_messages(db_session, user, seeded_places):
    batha = seeded_places["Musée Batha"]
    service, _, _ = make_service([make_hit(batha)])

    response = service.ask(db_session, user, "Quel est le tarif du musée Batha ?")

    conversation = db_session.get(Conversation, response.conversation_id)
    assert conversation.user_id == user.id
    assert conversation.title == "Quel est le tarif du musée Batha ?"
    messages = db_session.query(Message).order_by(Message.created_at, Message.id).all()
    assert [m.sender for m in messages] == [SenderType.USER, SenderType.BOT]
    sources = json.loads(messages[1].sources_json)
    assert sources[0]["place_name"] == "Musée Batha"


def test_ask_without_relevant_chunks_returns_fixed_message_without_llm(db_session, user, seeded_places):
    batha = seeded_places["Musée Batha"]
    service, gemini, _ = make_service([make_hit(batha, distance=0.99)])

    response = service.ask(db_session, user, "Quelle est la capitale du Japon ?")

    assert response.answer == NO_INFO_MESSAGES["fr"]
    assert response.sources == []
    assert gemini.prompts == []  # Gemini n'a jamais été appelé : zéro risque d'hallucination
    assert db_session.query(Message).count() == 2  # l'échange est quand même historisé


def test_no_info_message_follows_preferred_language(db_session, other_user):
    service, _, _ = make_service(hits=[], count=0)
    response = service.ask(db_session, other_user, "What is the capital of Japan?")
    assert response.answer == NO_INFO_MESSAGES["en"]


def test_system_prompt_uses_darija_for_darija_user(db_session, user, seeded_places):
    user.preferred_language = "darija"
    db_session.commit()
    service, gemini, _ = make_service([make_hit(seeded_places["Musée Batha"])])
    service.ask(db_session, user, "شحال ثمن الدخول؟")
    assert "darija" in gemini.system_instructions[0]


def test_gemini_failure_raises_and_persists_nothing(db_session, user, seeded_places):
    service, _, _ = make_service([make_hit(seeded_places["Musée Batha"])], fail=True)

    with pytest.raises(AIServiceError):
        service.ask(db_session, user, "Quel est le tarif ?")

    assert db_session.query(Conversation).count() == 0
    assert db_session.query(Message).count() == 0


def test_follow_up_question_includes_history(db_session, user, seeded_places):
    batha = seeded_places["Musée Batha"]
    service, gemini, _ = make_service([make_hit(batha)], answer="Première réponse.")

    first = service.ask(db_session, user, "Parle-moi du musée Batha")
    service.ask(db_session, user, "Et le tarif ?", conversation_id=first.conversation_id)

    assert "HISTORIQUE RÉCENT" not in gemini.prompts[0]
    assert "HISTORIQUE RÉCENT" in gemini.prompts[1]
    assert "Parle-moi du musée Batha" in gemini.prompts[1]
    assert db_session.query(Message).count() == 4


def test_cannot_use_someone_elses_conversation(db_session, user, other_user, seeded_places):
    service, _, _ = make_service([make_hit(seeded_places["Musée Batha"])])
    first = service.ask(db_session, user, "Bonjour Fès")

    with pytest.raises(ConversationNotFoundError):
        service.ask(db_session, other_user, "Je m'invite", conversation_id=first.conversation_id)
    with pytest.raises(ConversationNotFoundError):
        service.ask(db_session, user, "Inexistante", conversation_id=9999)
