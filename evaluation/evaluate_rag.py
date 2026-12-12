#!/usr/bin/env python
"""
Évaluation RAGAS du pipeline RAG de FèsGuide AI (juge et embeddings : Google Gemini).

Étapes :
  1. Pour chaque question du jeu de test, interroge le pipeline RAG du backend
     (ChromaDB + horaires/tarifs SQLite + Gemini) et collecte `answer` et `contexts`.
     Rien n'est écrit dans la base du backend (pas de conversation ni de message créés).
  2. Évalue avec RAGAS, Gemini servant de LLM juge et d'embeddings (aucune clé OpenAI).
  3. Affiche un tableau (scores par question + moyennes) et exporte
     evaluation/results/ragas_report.csv et ragas_report.json.

Les 4 axes :
  1. Retrieval Accuracy   -> context_precision, context_recall
  2. Factuality           -> faithfulness
  3. Relevance            -> answer_relevancy
  4. Integration Quality  -> context_entity_recall (RAGAS)
                             + integration_quality (contrôle déterministe, sans appel LLM :
                               la réponse contient-elle à la fois les faits historiques/culturels
                               ET les faits pratiques horaires/tarifs attendus ?)

Usage (depuis la racine du projet) :
    python evaluation/evaluate_rag.py --limit 2     # test rapide
    python evaluation/evaluate_rag.py               # évaluation complète
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import re
import sys
import threading
import time
import unicodedata
import warnings
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Sequence

EVAL_DIR = Path(__file__).resolve().parent
PROJECT_DIR = EVAL_DIR.parent
BACKEND_DIR = PROJECT_DIR / "backend"
DEFAULT_DATASET = EVAL_DIR / "eval_dataset.json"
DEFAULT_RESULTS_DIR = EVAL_DIR / "results"
ORIGINAL_CWD = Path.cwd()  # pour résoudre les chemins passés en ligne de commande

# Pas de télémétrie RAGAS, et pas de bruit de dépréciation (LangchainLLMWrapper est signalé « deprecated »
# dans RAGAS 0.4 mais reste fonctionnel).
os.environ.setdefault("RAGAS_DO_NOT_TRACK", "true")
warnings.filterwarnings("ignore", category=DeprecationWarning)

for _stream in (sys.stdout, sys.stderr):  # accents corrects dans la console Windows
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# --------------------------------------------------------------------------- #
# Colonnes, axes
# --------------------------------------------------------------------------- #
RAGAS_COLUMNS = ["context_precision", "context_recall", "faithfulness", "answer_relevancy", "context_entity_recall"]
SCORE_COLUMNS = RAGAS_COLUMNS + ["integration_quality"]
SHORT_NAMES = {
    "context_precision": "ctx_prec",
    "context_recall": "ctx_rec",
    "faithfulness": "faith",
    "answer_relevancy": "ans_rel",
    "context_entity_recall": "ent_rec",
    "integration_quality": "integ",
}
AXES = [
    ("1. Retrieval Accuracy", ["context_precision", "context_recall"]),
    ("2. Factuality (anti-hallucination)", ["faithfulness"]),
    ("3. Relevance", ["answer_relevancy"]),
    ("4. Integration Quality", ["context_entity_recall", "integration_quality"]),
]
APPROX_JUDGE_CALLS_PER_QUESTION = 14  # faithfulness 2 + precision ~6 + recall 1 + relevancy 3 + entity recall 2


# --------------------------------------------------------------------------- #
# Utilitaires généraux
# --------------------------------------------------------------------------- #
def log(message: str = "") -> None:
    print(message, flush=True)


def resolve_user_path(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else (ORIGINAL_CWD / path).resolve()


def is_nan(value: Any) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


def clean(value: Any) -> Any:
    """Convertit NaN -> None et les types numpy en types Python (sérialisation JSON)."""
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        try:
            value = value.item()
        except Exception:
            pass
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    return value


class Throttle:
    """Impose un intervalle minimal entre deux appels (thread-safe) : respect du quota RPM de Gemini."""

    def __init__(self, rpm: float):
        self.min_interval = 60.0 / rpm if rpm and rpm > 0 else 0.0
        self._lock = threading.Lock()
        self._next_slot = 0.0

    def wait(self) -> None:
        if self.min_interval <= 0:
            return
        with self._lock:
            now = time.monotonic()
            sleep_for = max(0.0, self._next_slot - now)
            self._next_slot = max(now, self._next_slot) + self.min_interval
        if sleep_for > 0:
            time.sleep(sleep_for)


# --------------------------------------------------------------------------- #
# Contrôle d'intégration (déterministe)
# --------------------------------------------------------------------------- #
def normalize_text(text: str) -> str:
    """Minuscules, sans accents, « 10 h » -> « 10h », espaces normalisés."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("\u00a0", " ").replace("\u202f", " ").replace("’", "'")
    text = re.sub(r"(\d)\s*h\b", r"\1h", text)
    return re.sub(r"\s+", " ", text).strip()


def keyword_coverage(answer: str, specs: Sequence[str]) -> Optional[float]:
    """Part des critères présents dans la réponse. Chaque critère accepte des variantes séparées par « | »."""
    if not specs:
        return None
    normalized_answer = normalize_text(answer)
    hits = 0
    for spec in specs:
        alternatives = [normalize_text(alt) for alt in spec.split("|") if alt.strip()]
        if any(alt in normalized_answer for alt in alternatives):
            hits += 1
    return hits / len(specs)


def integration_scores(item: Dict[str, Any], answer: str) -> Dict[str, Optional[float]]:
    """Fusion historique (ChromaDB) + pratique (SQLite) dans la réponse finale.
    Défini uniquement pour les questions marquées `requires_fusion` ; sinon None (exclu des moyennes)."""
    if not item.get("requires_fusion"):
        return {"integration_history": None, "integration_practical": None, "integration_quality": None}
    history = keyword_coverage(answer, item.get("expected_history_keywords", []))
    practical = keyword_coverage(answer, item.get("expected_practical_keywords", []))
    parts = [p for p in (history, practical) if p is not None]
    quality = sum(parts) / len(parts) if parts else None
    return {"integration_history": history, "integration_practical": practical, "integration_quality": quality}


# --------------------------------------------------------------------------- #
# Chargement du jeu de test
# --------------------------------------------------------------------------- #
def load_dataset(path: Path, limit: Optional[int]) -> List[Dict[str, Any]]:
    if not path.exists():
        sys.exit(f"Jeu de test introuvable : {path}")
    items = json.loads(path.read_text(encoding="utf-8"))
    for index, item in enumerate(items):
        missing = [k for k in ("id", "question", "ground_truth") if not item.get(k)]
        if missing:
            sys.exit(f"Entrée {index} de {path.name} invalide : champs manquants {missing}")
    return items[:limit] if limit else items


# --------------------------------------------------------------------------- #
# Étape 1 : interroger le pipeline RAG du backend
# --------------------------------------------------------------------------- #
def load_backend() -> SimpleNamespace:
    if not BACKEND_DIR.exists():
        sys.exit(f"Dossier backend introuvable : {BACKEND_DIR}. Placez evaluation/ à la racine du projet.")
    os.chdir(BACKEND_DIR)  # .env, SQLite et chroma_db sont résolus comme dans le backend
    sys.path.insert(0, str(BACKEND_DIR))
    try:
        from app.config import settings
        from app.database import SessionLocal
        from app.services.gemini_client import get_gemini_client
        from app.services.rag_service import (
            LANGUAGE_LABELS,
            NO_INFO_MESSAGES,
            SYSTEM_PROMPT,
            RAGService,
            get_collection,
        )
    except Exception as exc:  # noqa: BLE001
        sys.exit(
            f"Impossible de charger le backend ({type(exc).__name__}: {exc}).\n"
            "Vérifiez que backend/.env existe (SECRET_KEY, GEMINI_API_KEY) et que les dépendances sont installées :\n"
            "  pip install -r evaluation/requirements-eval.txt"
        )
    return SimpleNamespace(
        settings=settings,
        SessionLocal=SessionLocal,
        get_gemini_client=get_gemini_client,
        LANGUAGE_LABELS=LANGUAGE_LABELS,
        NO_INFO_MESSAGES=NO_INFO_MESSAGES,
        SYSTEM_PROMPT=SYSTEM_PROMPT,
        RAGService=RAGService,
        get_collection=get_collection,
    )


def run_pipeline(backend: SimpleNamespace, service: Any, db: Any, question: str, language: str,
                 include_sql: bool) -> Dict[str, Any]:
    """Reproduit RAGService.ask() sans filtres et SANS persistance, en renvoyant aussi les contextes.

    Si vous modifiez la logique de RAGService.ask(), mettez cette fonction à jour.
    """
    lang = language if language in backend.LANGUAGE_LABELS else "fr"
    chunks = service.retrieve(question)  # ChromaDB, n_results et seuil de distance du backend
    if not chunks:
        return {"answer": backend.NO_INFO_MESSAGES[lang], "contexts": [], "retrieved_places": []}

    sources = service._unique_sources(chunks)
    places = service._load_places(db, [s.place_id for s in sources])  # SQLite : horaires et tarifs
    prompt = service._build_prompt(question, chunks, places, [])
    answer = service.gemini.generate(
        prompt=prompt,
        system_instruction=backend.SYSTEM_PROMPT.format(language=backend.LANGUAGE_LABELS[lang]),
    )

    contexts = [f"[{c.place_name}] {c.text}" for c in chunks]  # rang de ChromaDB conservé
    if include_sql:
        seen = set()
        for c in chunks:
            place = places.get(c.place_id)
            if place is None or c.place_id in seen:
                continue
            seen.add(c.place_id)
            contexts.append(
                f"INFORMATIONS PRATIQUES — {place.name} | Horaires : {place.opening_hours or 'non renseignés'} "
                f"| Tarif : {place.entry_fee or 'non renseigné'}"
            )
    return {"answer": answer, "contexts": contexts, "retrieved_places": [s.place_name for s in sources]}


def collect_outputs(backend: SimpleNamespace, items: List[Dict[str, Any]], rpm: float, include_sql: bool,
                    cache_path: Path, refresh: bool) -> List[Dict[str, Any]]:
    service = backend.RAGService(gemini=backend.get_gemini_client(), collection=backend.get_collection())
    if service.collection.count() == 0:
        sys.exit("La base vectorielle ChromaDB est vide. Lancez d'abord, dans backend/ : python -m scripts.ingest --reset")

    cache: Dict[str, Any] = {}
    if cache_path.exists() and not refresh:
        try:
            cache = {e["id"]: e for e in json.loads(cache_path.read_text(encoding="utf-8")).get("entries", [])}
        except (ValueError, KeyError):
            cache = {}

    throttle = Throttle(rpm)
    outputs: List[Dict[str, Any]] = []
    db = backend.SessionLocal()
    try:
        for index, item in enumerate(items, start=1):
            cached = cache.get(item["id"])
            if cached and cached.get("question") == item["question"] and cached.get("include_sql") == include_sql:
                log(f"[{index}/{len(items)}] {item['id']} : réponse déjà collectée (cache)")
                outputs.append(cached)
                continue

            log(f"[{index}/{len(items)}] {item['id']} : {item['question'][:70]}")
            result: Optional[Dict[str, Any]] = None
            started = time.monotonic()
            for attempt in range(1, 4):
                throttle.wait()
                try:
                    result = run_pipeline(backend, service, db, item["question"], item.get("language", "fr"), include_sql)
                    break
                except Exception as exc:  # noqa: BLE001  (quota 429, réseau...)
                    wait = 30 * attempt
                    log(f"   ! tentative {attempt}/3 échouée ({type(exc).__name__}: {str(exc)[:120]}). Pause de {wait}s.")
                    time.sleep(wait)
            if result is None:
                sys.exit(f"Le pipeline n'a pas répondu pour {item['id']} après 3 tentatives (quota ou réseau ?).")

            entry = {
                "id": item["id"],
                "question": item["question"],
                "include_sql": include_sql,
                "latency_s": round(time.monotonic() - started, 2),
                **result,
            }
            outputs.append(entry)
            cache[item["id"]] = entry
            cache_path.parent.mkdir(parents=True, exist_ok=True)  # sauvegarde progressive : reprise possible
            cache_path.write_text(
                json.dumps({"entries": list(cache.values())}, ensure_ascii=False, indent=2), encoding="utf-8"
            )
    finally:
        db.close()
    return outputs


# --------------------------------------------------------------------------- #
# Étape 2 : évaluation RAGAS avec Gemini
# --------------------------------------------------------------------------- #
def build_judge(judge_model: str, rpm: float, embed_rpm: float, embedding_model: str):
    """LLM juge et embeddings Gemini (langchain-google-genai), avec limitation du débit."""
    try:
        from langchain_core.rate_limiters import InMemoryRateLimiter
        from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
    except ImportError as exc:
        sys.exit(f"Dépendance manquante : {exc}. Lancez : pip install -r evaluation/requirements-eval.txt")

    rate_limiter = InMemoryRateLimiter(
        requests_per_second=rpm / 60.0, check_every_n_seconds=0.1, max_bucket_size=1
    )
    llm = ChatGoogleGenerativeAI(
        model=judge_model,
        temperature=0,  # juge déterministe
        max_retries=3,
        rate_limiter=rate_limiter,
    )

    embed_throttle = Throttle(embed_rpm)

    class ThrottledEmbeddings(GoogleGenerativeAIEmbeddings):
        """Embeddings Gemini avec limitation du débit (les appels asynchrones passent par les méthodes synchrones)."""

        def embed_query(self, *args, **kwargs):
            embed_throttle.wait()
            return super().embed_query(*args, **kwargs)

        def embed_documents(self, *args, **kwargs):
            embed_throttle.wait()
            return super().embed_documents(*args, **kwargs)

        async def aembed_query(self, *args, **kwargs):
            return await asyncio.to_thread(self.embed_query, *args, **kwargs)

        async def aembed_documents(self, *args, **kwargs):
            return await asyncio.to_thread(self.embed_documents, *args, **kwargs)

    embeddings = ThrottledEmbeddings(model=embedding_model)
    return llm, embeddings


def load_ragas_metrics(strictness: int) -> List[Any]:
    try:
        from ragas import metrics as rm
    except ImportError as exc:
        sys.exit(f"RAGAS n'est pas installé ({exc}). Lancez : pip install -r evaluation/requirements-eval.txt")

    metrics: List[Any] = []
    required = [
        ("Faithfulness", {}),
        ("LLMContextPrecisionWithReference", {}),
        ("LLMContextRecall", {}),
        ("ResponseRelevancy", {"strictness": strictness}),
    ]
    for class_name, kwargs in required:
        cls = getattr(rm, class_name, None)
        if cls is None:
            sys.exit(
                f"La métrique RAGAS « {class_name} » est introuvable dans votre version de ragas.\n"
                "Ce script cible ragas 0.4.x : pip install \"ragas>=0.4.4,<0.5\""
            )
        metrics.append(cls(**kwargs))

    entity_cls = getattr(rm, "ContextEntityRecall", None)
    if entity_cls is None:
        log("! ContextEntityRecall est absente de cette version de ragas : seul integration_quality mesurera l'axe 4.")
    else:
        metrics.append(entity_cls())
    return metrics


def rename_metric_columns(columns: Sequence[str]) -> Dict[str, str]:
    """Associe les noms de colonnes RAGAS (variables selon la version) à nos noms canoniques."""
    mapping: Dict[str, str] = {}
    for column in columns:
        name = column.lower()
        if "entity" in name:
            mapping[column] = "context_entity_recall"
        elif "precision" in name:
            mapping[column] = "context_precision"
        elif "recall" in name:
            mapping[column] = "context_recall"
        elif "faith" in name:
            mapping[column] = "faithfulness"
        elif "relevan" in name:
            mapping[column] = "answer_relevancy"
    return mapping


def run_ragas(rows: List[Dict[str, Any]], args: argparse.Namespace, judge_model: str, embedding_model: str):
    try:
        from ragas import EvaluationDataset, evaluate
        from ragas.embeddings import LangchainEmbeddingsWrapper
        from ragas.llms import LangchainLLMWrapper
        from ragas.run_config import RunConfig
    except ImportError as exc:
        sys.exit(
            f"Import RAGAS impossible ({exc}).\nCe script cible ragas 0.4.x : pip install \"ragas>=0.4.4,<0.5\""
        )

    llm, embeddings = build_judge(judge_model, args.rpm, args.embed_rpm, embedding_model)
    ragas_llm = LangchainLLMWrapper(llm)
    ragas_embeddings = LangchainEmbeddingsWrapper(embeddings)
    metrics = load_ragas_metrics(args.strictness)

    samples = [
        {
            "user_input": r["question"],
            "retrieved_contexts": r["contexts"] or ["[aucun passage récupéré]"],
            "response": r["answer"],
            "reference": r["ground_truth"],
        }
        for r in rows
    ]
    dataset = EvaluationDataset.from_list(samples)

    # max_workers=1 : appels séquentiels ; le débit global est plafonné par le rate limiter du juge.
    run_config = RunConfig(timeout=300, max_retries=8, max_wait=90, max_workers=1, seed=42)
    result = evaluate(
        dataset=dataset,
        metrics=metrics,
        llm=ragas_llm,
        embeddings=ragas_embeddings,
        run_config=run_config,
        raise_exceptions=False,  # un échec ponctuel (quota, JSON invalide) donne NaN au lieu d'arrêter l'évaluation
        show_progress=True,
    )
    df = result.to_pandas()
    if len(df) != len(rows):
        sys.exit(f"RAGAS a renvoyé {len(df)} lignes pour {len(rows)} questions : résultats inexploitables.")
    return df.rename(columns=rename_metric_columns(df.columns))


# --------------------------------------------------------------------------- #
# Étape 3 : rapport
# --------------------------------------------------------------------------- #
def build_report(rows: List[Dict[str, Any]], scores_df) -> Any:
    import pandas as pd

    records = []
    for index, row in enumerate(rows):
        record: Dict[str, Any] = {
            "id": row["id"],
            "category": row.get("category", ""),
            "language": row.get("language", "fr"),
            "question": row["question"],
            "answer": row["answer"],
            "ground_truth": row["ground_truth"],
            "n_contexts": len(row["contexts"]),
            "retrieved_places": ", ".join(row.get("retrieved_places", [])),
            "contexts": " ||| ".join(row["contexts"]),
        }
        for metric in RAGAS_COLUMNS:
            record[metric] = clean(scores_df[metric].iloc[index]) if metric in scores_df.columns else None
        record.update(integration_scores(row, row["answer"]))
        records.append(record)

    report = pd.DataFrame(records)
    for column in SCORE_COLUMNS + ["integration_history", "integration_practical"]:
        if column in report.columns:
            report[column] = pd.to_numeric(report[column], errors="coerce")
    return report


def summarize(report) -> Dict[str, Any]:
    averages: Dict[str, Optional[float]] = {}
    valid_counts: Dict[str, int] = {}
    for metric in SCORE_COLUMNS:
        series = report[metric] if metric in report.columns else None
        if series is None:
            averages[metric], valid_counts[metric] = None, 0
            continue
        valid_counts[metric] = int(series.notna().sum())
        averages[metric] = clean(float(series.mean())) if valid_counts[metric] else None

    axes: Dict[str, Dict[str, Optional[float]]] = {
        axis_name: {metric: averages.get(metric) for metric in metrics} for axis_name, metrics in AXES
    }
    return {"averages": averages, "valid_counts": valid_counts, "axes": axes}


def fmt(value: Optional[float]) -> str:
    return "n/a" if is_nan(value) else f"{value:.2f}"


def print_report(report, summary: Dict[str, Any], meta: Dict[str, Any]) -> None:
    columns = [c for c in SCORE_COLUMNS if c in report.columns]
    header = f"{'ID':<5}{'Question':<42}" + "".join(f"{SHORT_NAMES[c]:>10}" for c in columns)
    line = "─" * len(header)

    log("\n" + "═" * len(header))
    log(" RÉSULTATS RAGAS – FèsGuide AI".ljust(len(header) - 1))
    log(f" Juge : {meta['judge_model']} | Embeddings : {meta['embedding_model']} | ragas {meta['ragas_version']}")
    log("═" * len(header))
    log(header)
    log(line)
    for _, row in report.iterrows():
        question = row["question"] if len(row["question"]) <= 39 else row["question"][:38] + "…"
        log(f"{row['id']:<5}{question:<42}" + "".join(f"{fmt(row[c]):>10}" for c in columns))
    log(line)
    log(f"{'MOY.':<5}{'(moyenne, hors n/a)':<42}" + "".join(f"{fmt(summary['averages'][c]):>10}" for c in columns))
    log(line)

    log("\nMoyennes par axe d'évaluation :")
    for axis_name, metrics in summary["axes"].items():
        details = "  |  ".join(f"{m} = {fmt(v)}" for m, v in metrics.items())
        log(f"  {axis_name:<38} {details}")

    log("\nLégende : ctx_prec = context_precision, ctx_rec = context_recall, faith = faithfulness,")
    log("          ans_rel = answer_relevancy, ent_rec = context_entity_recall,")
    log("          integ = integration_quality (uniquement les questions mêlant histoire + horaires/tarifs).")
    log("          Lecture indicative : >= 0.80 bon, 0.60-0.80 moyen, < 0.60 à améliorer. n/a = non calculé.")

    missing = {m: len(report) - n for m, n in summary["valid_counts"].items() if m != "integration_quality" and n < len(report)}
    if missing:
        log("\n! Valeurs manquantes (échec du juge : quota 429, JSON invalide, délai dépassé) : "
            + ", ".join(f"{m} ({n} question(s))" for m, n in missing.items()))
        log("  Relancez : les réponses du pipeline sont en cache, seule l'évaluation est refaite.")


def export_report(report, summary: Dict[str, Any], meta: Dict[str, Any], output_dir: Path) -> List[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "ragas_report.csv"
    json_path = output_dir / "ragas_report.json"

    report.to_csv(csv_path, index=False, encoding="utf-8-sig")  # utf-8-sig : accents corrects dans Excel

    rows = []
    for _, row in report.iterrows():
        record = {k: clean(v) for k, v in row.to_dict().items()}
        record["contexts"] = [c for c in str(row["contexts"]).split(" ||| ") if c]
        rows.append(record)
    payload = {"meta": meta, "summary": summary, "rows": rows}
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return [csv_path, json_path]


# --------------------------------------------------------------------------- #
# Programme principal
# --------------------------------------------------------------------------- #
def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Évaluation RAGAS de FèsGuide AI (juge Gemini).")
    parser.add_argument("--dataset", default=str(DEFAULT_DATASET), help="Jeu de test JSON (défaut : evaluation/eval_dataset.json)")
    parser.add_argument("--limit", type=int, default=None, help="N'évaluer que les N premières questions (test rapide)")
    parser.add_argument("--rpm", type=float, default=12.0,
                        help="Requêtes/minute max vers le LLM Gemini (défaut 12, marge sous les 15 RPM gratuits)")
    parser.add_argument("--embed-rpm", type=float, default=60.0, help="Requêtes/minute max pour les embeddings (défaut 60)")
    parser.add_argument("--judge-model", default=None,
                        help="Modèle juge (défaut : variable EVAL_JUDGE_MODEL, sinon GEMINI_MODEL de backend/.env)")
    parser.add_argument("--embedding-model", default=None,
                        help="Modèle d'embeddings du juge (défaut : GEMINI_EMBEDDING_MODEL de backend/.env)")
    parser.add_argument("--strictness", type=int, default=3,
                        help="Nombre de questions générées par answer_relevancy (défaut 3 ; 1 = 2 appels en moins par question)")
    parser.add_argument("--chunks-only", action="store_true",
                        help="Ne pas inclure les infos SQLite (horaires/tarifs) dans les contextes évalués")
    parser.add_argument("--collect-only", action="store_true", help="Collecter les réponses du pipeline sans lancer RAGAS")
    parser.add_argument("--refresh", action="store_true", help="Ignorer le cache et réinterroger le pipeline")
    parser.add_argument("--output-dir", default=None, help="Dossier de sortie (défaut : evaluation/results)")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> None:
    args = parse_args(argv)
    started = time.monotonic()

    dataset_path = resolve_user_path(args.dataset)
    output_dir = resolve_user_path(args.output_dir) if args.output_dir else DEFAULT_RESULTS_DIR
    items = load_dataset(dataset_path, args.limit)

    backend = load_backend()  # change aussi le répertoire courant vers backend/
    api_key = backend.settings.GEMINI_API_KEY
    if not api_key:
        sys.exit("GEMINI_API_KEY est vide : renseignez-la dans backend/.env")
    os.environ["GOOGLE_API_KEY"] = api_key  # lue par langchain-google-genai (aucune clé OpenAI nécessaire)

    judge_model = args.judge_model or os.getenv("EVAL_JUDGE_MODEL") or backend.settings.GEMINI_MODEL
    embedding_model = args.embedding_model or backend.settings.GEMINI_EMBEDDING_MODEL
    estimated_minutes = len(items) * (APPROX_JUDGE_CALLS_PER_QUESTION + 1) / args.rpm

    log(f"FèsGuide AI – évaluation RAGAS sur {len(items)} question(s)")
    log(f"Pipeline : {backend.settings.GEMINI_MODEL} | Juge : {judge_model} | Embeddings : {embedding_model}")
    log(f"Débit limité à {args.rpm:g} requêtes/min (durée estimée ≈ {estimated_minutes:.0f} min)\n")

    log("Étape 1/3 – Interrogation du pipeline RAG")
    outputs = collect_outputs(backend, items, args.rpm, not args.chunks_only, output_dir / "pipeline_outputs.json", args.refresh)
    by_id = {o["id"]: o for o in outputs}
    rows = [{**item, **by_id[item["id"]]} for item in items]
    if args.collect_only:
        log(f"\nRéponses enregistrées dans {output_dir / 'pipeline_outputs.json'}")
        return

    log("\nÉtape 2/3 – Évaluation RAGAS (Gemini comme juge)")
    scores_df = run_ragas(rows, args, judge_model, embedding_model)

    log("\nÉtape 3/3 – Rapport")
    report = build_report(rows, scores_df)
    summary = summarize(report)
    try:
        from importlib.metadata import version

        ragas_version = version("ragas")
    except Exception:  # noqa: BLE001
        ragas_version = "inconnue"
    meta = {
        "date_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "n_questions": len(rows),
        "pipeline_model": backend.settings.GEMINI_MODEL,
        "judge_model": judge_model,
        "embedding_model": embedding_model,
        "ragas_version": ragas_version,
        "rag_n_results": backend.settings.RAG_N_RESULTS,
        "rag_max_distance": backend.settings.RAG_MAX_DISTANCE,
        "sql_contexts_included": not args.chunks_only,
        "answer_relevancy_strictness": args.strictness,
        "rpm_limit": args.rpm,
        "duration_s": round(time.monotonic() - started, 1),
    }
    print_report(report, summary, meta)
    paths = export_report(report, summary, meta, output_dir)
    log("\nFichiers générés :")
    for path in paths:
        log(f"  - {path}")
    log(f"Durée totale : {meta['duration_s'] / 60:.1f} min")


if __name__ == "__main__":
    main()
