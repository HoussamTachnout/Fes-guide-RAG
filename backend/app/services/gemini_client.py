import logging
import time
from functools import lru_cache
from typing import Callable, List, Optional, TypeVar

from google import genai
from google.genai import types

from app.config import settings

logger = logging.getLogger(__name__)

T = TypeVar("T")

TASK_DOCUMENT = "RETRIEVAL_DOCUMENT"  # à l'ingestion
TASK_QUERY = "RETRIEVAL_QUERY"        # à la recherche
EMBED_BATCH_SIZE = 20


class GeminiError(Exception):
    """Erreur d'appel à l'API Gemini (clé absente, quota, réseau, réponse vide...)."""


class GeminiClient:
    """Enveloppe fine autour du SDK google-genai : embeddings + génération de texte."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        embedding_model: Optional[str] = None,
    ):
        key = api_key or settings.GEMINI_API_KEY
        if not key:
            raise GeminiError("GEMINI_API_KEY n'est pas configurée (voir backend/.env).")
        self._client = genai.Client(api_key=key)
        self.model = model or settings.GEMINI_MODEL
        self.embedding_model = embedding_model or settings.GEMINI_EMBEDDING_MODEL

    # ------------------------------------------------------------------ #
    @staticmethod
    def _with_retry(fn: Callable[[], T], what: str, retries: int, base_wait: float) -> T:
        for attempt in range(1, retries + 1):
            try:
                return fn()
            except Exception as exc:
                if attempt == retries:
                    raise GeminiError(f"{what} a échoué : {exc}") from exc
                wait = base_wait * 2 ** (attempt - 1)
                logger.warning("%s : tentative %d/%d échouée (%s). Nouvel essai dans %.1fs",
                               what, attempt, retries, exc, wait)
                time.sleep(wait)
        raise GeminiError(f"{what} a échoué")  # inatteignable, pour le typage

    # ------------------------------------------------------------------ #
    def embed_documents(self, texts: List[str], retries: int = 4, base_wait: float = 4.0) -> List[List[float]]:
        """Embeddings pour l'ingestion (task_type RETRIEVAL_DOCUMENT), par lots."""
        vectors: List[List[float]] = []
        for i in range(0, len(texts), EMBED_BATCH_SIZE):
            batch = texts[i : i + EMBED_BATCH_SIZE]

            def call(batch=batch):
                response = self._client.models.embed_content(
                    model=self.embedding_model,
                    contents=batch,
                    config=types.EmbedContentConfig(task_type=TASK_DOCUMENT),
                )
                return [list(e.values) for e in response.embeddings]

            vectors.extend(self._with_retry(call, "Embedding des documents", retries, base_wait))
            time.sleep(1)  # ménage le quota de l'offre gratuite
        return vectors

    def embed_query(self, text: str, retries: int = 2, base_wait: float = 1.0) -> List[float]:
        """Embedding d'une question utilisateur (task_type RETRIEVAL_QUERY)."""

        def call():
            response = self._client.models.embed_content(
                model=self.embedding_model,
                contents=[text],
                config=types.EmbedContentConfig(task_type=TASK_QUERY),
            )
            return list(response.embeddings[0].values)

        return self._with_retry(call, "Embedding de la question", retries, base_wait)

    def generate(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
        temperature: float = 0.2,
        max_output_tokens: int = 1024,
        retries: int = 2,
        base_wait: float = 1.5,
    ) -> str:
        """Génération de texte. Température basse pour rester factuel."""

        def call() -> str:
            response = self._client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=temperature,
                    max_output_tokens=max_output_tokens,
                ),
            )
            text = (response.text or "").strip()
            if not text:
                raise ValueError("réponse vide ou bloquée par les filtres de sécurité")
            return text

        return self._with_retry(call, "Génération de la réponse", retries, base_wait)


@lru_cache
def get_gemini_client() -> GeminiClient:
    return GeminiClient()
