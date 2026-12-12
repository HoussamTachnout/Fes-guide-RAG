from tests.conftest import register_user


# ---------- Lieux ----------
def test_list_places(client, seeded_places):
    response = client.get("/api/places")
    assert response.status_code == 200
    assert [p["name"] for p in response.json()] == ["Bab Bou Jeloud", "Tanneries Chouara", "Musée Batha"]


def test_filter_places_by_category(client, seeded_places):
    response = client.get("/api/places", params={"category": "artisanat"})
    assert [p["name"] for p in response.json()] == ["Tanneries Chouara"]


def test_filter_places_by_quartier(client, seeded_places):
    response = client.get("/api/places", params={"quartier": "Batha"})
    assert [p["name"] for p in response.json()] == ["Musée Batha"]


def test_filter_places_combined_and_empty(client, seeded_places):
    both = client.get("/api/places", params={"quartier": "Batha", "category": "monument"})
    assert len(both.json()) == 1
    none = client.get("/api/places", params={"quartier": "Batha", "category": "artisanat"})
    assert none.json() == []
    unknown = client.get("/api/places", params={"quartier": "Atlantide"})
    assert unknown.json() == []


def test_filter_places_invalid_category(client, seeded_places):
    assert client.get("/api/places", params={"category": "musee"}).status_code == 422


def test_get_place_detail_and_404(client, seeded_places):
    batha = seeded_places["Musée Batha"]
    ok = client.get(f"/api/places/{batha.id}")
    assert ok.status_code == 200
    assert ok.json()["opening_hours"] == "10h-18h, fermé le mardi."
    assert client.get("/api/places/9999").status_code == 404


# ---------- Favoris ----------
def test_favorites_require_authentication(client, seeded_places):
    assert client.get("/api/favorites").status_code == 401
    assert client.post("/api/favorites/1").status_code == 401


def test_toggle_favorite_on_then_off(client, seeded_places, auth_headers):
    place_id = seeded_places["Bab Bou Jeloud"].id

    on = client.post(f"/api/favorites/{place_id}", headers=auth_headers)
    assert on.status_code == 200
    assert on.json() == {"place_id": place_id, "is_favorite": True}

    listed = client.get("/api/favorites", headers=auth_headers).json()
    assert len(listed) == 1
    assert listed[0]["place"]["name"] == "Bab Bou Jeloud"

    off = client.post(f"/api/favorites/{place_id}", headers=auth_headers)
    assert off.json() == {"place_id": place_id, "is_favorite": False}
    assert client.get("/api/favorites", headers=auth_headers).json() == []


def test_toggle_unknown_place_returns_404(client, auth_headers):
    assert client.post("/api/favorites/9999", headers=auth_headers).status_code == 404


def test_favorites_are_isolated_between_users(client, seeded_places, auth_headers, other_headers):
    place_id = seeded_places["Musée Batha"].id
    client.post(f"/api/favorites/{place_id}", headers=auth_headers)
    assert len(client.get("/api/favorites", headers=auth_headers).json()) == 1
    assert client.get("/api/favorites", headers=other_headers).json() == []
