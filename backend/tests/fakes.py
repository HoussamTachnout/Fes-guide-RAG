from app.services.gemini_client import GeminiError


class FakeGemini:
    """Remplace GeminiClient : aucun appel réseau, tout est enregistré pour les assertions."""

    def __init__(self, answer: str = "Réponse simulée.", fail: bool = False):
        self.answer = answer
        self.fail = fail
        self.embedded_queries = []
        self.prompts = []
        self.system_instructions = []

    def embed_query(self, text, **kwargs):
        self.embedded_queries.append(text)
        return [0.1, 0.2, 0.3]

    def generate(self, prompt, system_instruction=None, **kwargs):
        if self.fail:
            raise GeminiError("échec simulé")
        self.prompts.append(prompt)
        self.system_instructions.append(system_instruction)
        return self.answer


class FakeCollection:
    """Remplace la collection ChromaDB."""

    def __init__(self, hits=None, count=None):
        self.hits = hits or []
        self._count = len(self.hits) if count is None else count
        self.last_kwargs = None
        self.query_calls = 0

    def count(self):
        return self._count

    def query(self, **kwargs):
        self.query_calls += 1
        self.last_kwargs = kwargs
        return {
            "documents": [[h["text"] for h in self.hits]],
            "metadatas": [[h["metadata"] for h in self.hits]],
            "distances": [[h["distance"] for h in self.hits]],
        }


def make_hit(place, text="Extrait de test sur ce lieu.", distance=0.3):
    return {
        "text": text,
        "distance": distance,
        "metadata": {
            "place_id": place.id,
            "place_name": place.name,
            "quartier": place.quartier,
            "category": place.category,
            "chunk_index": 0,
        },
    }
