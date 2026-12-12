from app.services.rag_service import RAGService
from tests.fakes import FakeCollection, FakeGemini, make_hit


def build_service(seeded_places, answer="Le tarif est de 60 MAD.", fail=False):
    batha = seeded_places["Musée Batha"]
    gemini = FakeGemini(answer=answer, fail=fail)
    collection = FakeCollection([make_hit(batha, "Le palais Dar Batha est devenu musée en 1915.")])
    return RAGService(gemini, collection), gemini, collection


def test_ask_requires_authentication(client, seeded_places, use_rag):
    service, _, _ = build_service(seeded_places)
    use_rag(service)
    response = client.post("/api/chat/ask", json={"question": "Bonjour"})
    assert response.status_code == 401


def test_ask_returns_answer_and_sources(client, seeded_places, auth_headers, use_rag):
    service, _, _ = build_service(seeded_places)
    use_rag(service)
    batha = seeded_places["Musée Batha"]

    response = client.post(
        "/api/chat/ask", json={"question": "Quel est le tarif du musée Batha ?"}, headers=auth_headers
    )

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "Le tarif est de 60 MAD."
    assert body["conversation_id"] >= 1
    assert body["sources"] == [
        {"place_id": batha.id, "place_name": "Musée Batha", "quartier": "Batha", "category": "monument"}
    ]


def test_conversation_flow_and_history(client, seeded_places, auth_headers, use_rag):
    service, gemini, _ = build_service(seeded_places)
    use_rag(service)

    first = client.post("/api/chat/ask", json={"question": "Parle-moi du musée Batha"}, headers=auth_headers).json()
    second = client.post(
        "/api/chat/ask",
        json={"question": "Et le tarif ?", "conversation_id": first["conversation_id"]},
        headers=auth_headers,
    ).json()
    assert second["conversation_id"] == first["conversation_id"]
    assert "HISTORIQUE RÉCENT" in gemini.prompts[1]

    conversations = client.get("/api/chat/conversations", headers=auth_headers).json()
    assert len(conversations) == 1
    assert conversations[0]["title"] == "Parle-moi du musée Batha"

    history = client.get(f"/api/chat/history/{first['conversation_id']}", headers=auth_headers).json()
    assert [m["sender"] for m in history["messages"]] == ["USER", "BOT", "USER", "BOT"]
    assert history["messages"][0]["sources"] == []
    assert history["messages"][1]["sources"][0]["place_name"] == "Musée Batha"


def test_conversations_are_private(client, seeded_places, auth_headers, other_headers, use_rag):
    service, _, _ = build_service(seeded_places)
    use_rag(service)
    conv_id = client.post("/api/chat/ask", json={"question": "Bonjour Fès"}, headers=auth_headers).json()[
        "conversation_id"
    ]

    assert client.get("/api/chat/conversations", headers=other_headers).json() == []
    assert client.get(f"/api/chat/history/{conv_id}", headers=other_headers).status_code == 404
    hijack = client.post(
        "/api/chat/ask", json={"question": "Je m'invite", "conversation_id": conv_id}, headers=other_headers
    )
    assert hijack.status_code == 404


def test_history_unknown_conversation_returns_404(client, auth_headers):
    assert client.get("/api/chat/history/9999", headers=auth_headers).status_code == 404


def test_ask_validation(client, seeded_places, auth_headers, use_rag):
    service, _, _ = build_service(seeded_places)
    use_rag(service)
    assert client.post("/api/chat/ask", json={"question": "a"}, headers=auth_headers).status_code == 422
    bad_category = client.post(
        "/api/chat/ask", json={"question": "Bonjour", "category": "musee"}, headers=auth_headers
    )
    assert bad_category.status_code == 422


def test_ask_forwards_filters_to_vector_search(client, seeded_places, auth_headers, use_rag):
    service, _, collection = build_service(seeded_places)
    use_rag(service)

    client.post(
        "/api/chat/ask",
        json={"question": "Que voir ?", "quartier": "Batha", "category": "monument"},
        headers=auth_headers,
    )

    assert collection.last_kwargs["where"] == {"$and": [{"quartier": "Batha"}, {"category": "monument"}]}


def test_gemini_failure_returns_503_and_saves_nothing(client, seeded_places, auth_headers, use_rag):
    service, _, _ = build_service(seeded_places, fail=True)
    use_rag(service)

    response = client.post("/api/chat/ask", json={"question": "Quel est le tarif ?"}, headers=auth_headers)

    assert response.status_code == 503
    assert client.get("/api/chat/conversations", headers=auth_headers).json() == []
