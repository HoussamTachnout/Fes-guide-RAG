# FèsGuide AI – Guide touristique et culturel intelligent de Fès

Projet académique de niveau Master : un assistant mobile qui répond aux questions des visiteurs de Fès
à partir d'une base de fiches culturelles, grâce à une architecture **RAG (Retrieval-Augmented Generation)**.
Le guide ne répond qu'avec les informations qu'il a retrouvées ; sinon il dit poliment qu'il ne sait pas.

## Fonctionnalités

- **Guide conversationnel** (français, anglais, darija) avec filtres par quartier et par catégorie.
- **Sources citées** sous chaque réponse (badges cliquables menant à la fiche du lieu).
- **Audio-guide** : lecture vocale des réponses (`expo-speech`).
- **Explorer Fès** : 15 lieux et thèmes, filtres par catégorie, recherche, fiche détaillée, favoris.
- **Historique** des conversations, rechargeables.
- **Comptes utilisateurs** : inscription, connexion par JWT, langue préférée.
- **Évaluation RAG automatisée** : benchmark **RAGAS** sur 4 axes (retrieval, factualité, pertinence, intégration ChromaDB + SQLite).

## Architecture

```text
 Application mobile (Expo)                      Backend FastAPI
 ┌────────────────────┐   REST + JWT   ┌──────────────────────────────────────────┐
 │ Chat / Lieux /     │ ─────────────► │ Routers : auth, chat, places, favorites  │
 │ Historique / Audio │ ◄───────────── │                                          │
 └────────────────────┘                │ RAGService                               │
                                       │  1. embedding de la question (Gemini)    │
                                       │  2. recherche ChromaDB (top 3 + filtres) │
                                       │  3. horaires/tarifs exacts depuis SQL    │
                                       │  4. prompt strict -> Gemini              │
                                       │  5. sauvegarde question + réponse        │
                                       └───────────┬───────────────┬──────────────┘
                                                   │               │
                                          SQLite / PostgreSQL   ChromaDB (persistant)
```

Diagrammes détaillés (PlantUML) dans [`docs/`](docs) :
[classes](docs/class-diagram.puml) · [séquence](docs/sequence-diagram.puml) · [déploiement](docs/deployment-diagram.puml).

## Stack technique

| Couche | Technologies |
|---|---|
| Backend | Python 3.11+, FastAPI, SQLAlchemy 2, Pydantic 2, JWT (`python-jose`), `passlib[bcrypt]` |
| IA / RAG | SDK `google-genai`, embeddings `models/gemini-embedding-001`, modèle génératif configurable, ChromaDB (`PersistentClient`) |
| Mobile | React Native + Expo (Expo Go), React Navigation, AsyncStorage, `expo-speech`, axios |
| Évaluation RAG | RAGAS 0.4.4, `langchain-google-genai`, `datasets`, `pandas` |
| Qualité / DevOps | pytest, Docker, docker-compose, PlantUML |

## Structure du projet

```text
fes-guide-rag/
├── backend/
│   ├── app/            # main, config, database, models, schemas, auth, routers, services
│   ├── data/           # fes_places.json + docs/ (15 fiches .md)
│   ├── scripts/        # ingest.py (SQL + ChromaDB)
│   ├── tests/          # pytest (auth, lieux/favoris, RAG mocké, chat API, dataset)
│   ├── Dockerfile  docker-compose.yml  requirements.txt  .env.example
├── evaluation/         # module isolé d'évaluation RAGAS
│   ├── eval_dataset.json     # 10 questions de référence (FR + EN)
│   ├── evaluate_rag.py       # pipeline d'évaluation + export CSV/JSON
│   ├── requirements-eval.txt # dépendances dédiées (.venv-eval)
│   └── results/              # ragas_report.csv, ragas_report.json, cache pipeline
├── mobile/             # application Expo
├── docs/               # diagrammes PlantUML
└── README.md
```

## Prérequis

- Python 3.11+
- Une clé API Gemini (Google AI Studio)
- Node.js compatible avec votre version d'Expo SDK (le SDK 57 demande Node 22.13 ou plus, voir la documentation Expo)
- L'application **Expo Go** sur le téléphone (même Wi-Fi que le PC)
- Docker (optionnel)

## Démarrage rapide – Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate            # Windows : .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env                 # puis renseigner SECRET_KEY et GEMINI_API_KEY
python -c "import secrets; print(secrets.token_hex(32))"   # pour générer SECRET_KEY

python -m scripts.ingest --reset --query "Quand visiter les tanneries ?"   # peuple SQL + ChromaDB
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

- Santé : http://localhost:8000/
- Documentation interactive : http://localhost:8000/docs (bouton **Authorize** pour coller le JWT)

### Variables d'environnement (`backend/.env`)

| Variable | Rôle | Défaut |
|---|---|---|
| `SECRET_KEY` | Clé de signature des JWT (obligatoire) | – |
| `GEMINI_API_KEY` | Clé API Gemini (obligatoire pour ingestion, chat et évaluation) | – |
| `GEMINI_MODEL` | Modèle génératif | `gemini-flash-lite-latest` |
| `GEMINI_EMBEDDING_MODEL` | Modèle d'embedding | `models/gemini-embedding-001` |
| `DATABASE_URL` | SQLite en dev, PostgreSQL possible | `sqlite:///./fesguide.db` |
| `CHROMA_PERSIST_DIR`, `CHROMA_COLLECTION` | Stockage vectoriel | `./chroma_db`, `fes_guide` |
| `RAG_N_RESULTS` | Nombre de chunks récupérés | `3` |
| `RAG_MAX_DISTANCE` | Distance cosinus maximale acceptée | `0.75` |
| `CHUNK_SIZE`, `CHUNK_OVERLAP` | Découpage des fiches | `500`, `50` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Durée de vie du JWT | `1440` |
| `CORS_ORIGINS` | Origines autorisées | `*` |

## Docker

```bash
cd backend
docker compose up --build -d
docker compose run --rm api python -m scripts.ingest --reset
```

SQLite et ChromaDB sont stockés dans le volume `fes_storage` (persistant). Le fichier `.env` est injecté à l'exécution,
jamais copié dans l'image. Pour PostgreSQL : ajouter `psycopg2-binary` aux dépendances et changer `DATABASE_URL`.

## Tests

```bash
cd backend
pytest                                     # tous les tests
pytest --cov=app --cov-report=term-missing # avec couverture
```

Les tests n'appellent ni Gemini ni ChromaDB (faux services) : aucune clé API ni réseau nécessaire.
Ils couvrent l'authentification, les lieux et favoris, le service RAG (filtres, seuil de distance, prompt,
persistance, erreurs), l'API de chat et l'intégrité du dataset.

## Évaluation du RAG (RAGAS)

Un module dédié dans `evaluation/` mesure la qualité réelle du pipeline (**ChromaDB + SQLite + Gemini**) à l'aide du framework **RAGAS (v0.4.4)** sur un jeu de 10 questions réalistes (`eval_dataset.json`, dont une en anglais pour tester le multilingue). L'évaluation utilise directement **Google Gemini** (`gemini-flash-lite-latest` + `models/gemini-embedding-001`) via `GEMINI_API_KEY` de `backend/.env`, sans clé OpenAI.

### Exécution (environnement isolé)

```bash
python -m venv evaluation/.venv-eval
source evaluation/.venv-eval/bin/activate       # Windows : evaluation\.venv-eval\Scripts\Activate.ps1
pip install --no-cache-dir -r evaluation/requirements-eval.txt

# Test rapide sur 2 questions
python evaluation/evaluate_rag.py --limit 2 --strictness 1

# Évaluation complète (10 questions, débit plafonné à 12 RPM)
python evaluation/evaluate_rag.py --strictness 1
```

> **Note technique :** L'option `--strictness 1` est nécessaire avec `gemini-flash-lite-latest` (qui ne supporte pas les candidats multiples sur la métrique `answer_relevancy`). Les réponses du pipeline sont mises en cache dans `evaluation/results/pipeline_outputs.json` (`--refresh` pour forcer un recalcul, `--chunks-only` pour isoler ChromaDB sans les lignes SQL).

### Résultats obtenus (10 questions)

| Axe d'évaluation | Métrique(s) | Score moyen | Interprétation |
|---|---|---:|---|
| **1. Retrieval Accuracy** | `context_precision` / `context_recall` | **0.76** / **0.90** | Excellent rappel : ChromaDB remonte les bons passages sur 9/10 questions. |
| **2. Factuality** (anti-hallucination) | `faithfulness` | **0.86** | Réponses fidèles aux sources récupérées, faible taux d'hallucination. |
| **3. Relevance** | `answer_relevancy` | **0.86** | Réponses directement alignées sur la question posée (0.90 à 1.00 sur 9/10). |
| **4. Integration Quality** | `integration_quality` / `context_entity_recall` | **0.81** / **0.44** | Bonne fusion histoire (ChromaDB) + horaires/tarifs (SQLite) sur les questions hybrides (`1.00` sur les tanneries et le musée Batha). |

**Points clés de l'analyse :**
- **Multilingue validé (`q10` en anglais) :** `1.00` en `context_precision` et `context_recall`, `0.96` en `answer_relevancy`, confirmant la recherche cross-lingue des embeddings Gemini.
- **Point faible identifié (`q08`, itinéraire depuis Bab Bou Jeloud) :** score de `0.00` en retrieval/pertinence. Les questions d'itinéraires multi-étapes nécessitent de croiser plusieurs fiches simultanément, limite classique du *naive RAG* (hors `q08`, le `context_recall` atteint `1.00` et l'`answer_relevancy` dépasse `0.95`).
- **Transparence méthodologique :** le juge et le pipeline utilisent le même modèle (`gemini-flash-lite-latest`), ce qui peut légèrement surestimer les scores (configurable via `--judge-model`). Les rapports complets sont exportés dans `evaluation/results/ragas_report.csv` et `ragas_report.json`.

## Application mobile

```bash
cd mobile
npm install
npx expo install --fix       # aligne les paquets sur la version d'Expo SDK
npx expo start               # scanner le QR code avec Expo Go
```

L'adresse du backend est déduite automatiquement de l'IP du PC (port 8000). Si ce n'est pas possible
(mode tunnel, par exemple), copier `mobile/.env.example` en `.env` et renseigner `EXPO_PUBLIC_API_URL`.
Le backend doit être lancé avec `--host 0.0.0.0` et le port 8000 autorisé par le pare-feu.

## API REST

| Méthode | Route | Auth | Description |
|---|---|---|---|
| POST | `/api/auth/register` | – | Inscription (retourne un JWT) |
| POST | `/api/auth/login` | – | Connexion par nom d'utilisateur ou e-mail |
| GET | `/api/auth/me` | JWT | Profil courant |
| POST | `/api/chat/ask` | JWT | Question au guide (`question`, `conversation_id?`, `quartier?`, `category?`) |
| GET | `/api/chat/conversations` | JWT | Conversations de l'utilisateur |
| GET | `/api/chat/history/{id}` | JWT | Messages et sources d'une conversation |
| GET | `/api/places` | – | Lieux (`?quartier=...&category=...`) |
| GET | `/api/places/{id}` | – | Détail d'un lieu |
| GET | `/api/favorites` | JWT | Favoris de l'utilisateur |
| POST | `/api/favorites/{place_id}` | JWT | Ajoute ou retire un favori (toggle) |

Catégories : `monument`, `artisanat`, `gastronomie`, `pratique`. Langues : `fr`, `en`, `darija`.

## Fonctionnement du RAG

**Ingestion** (`scripts/ingest.py`) : les 15 lieux de `fes_places.json` sont insérés dans la table `places`
(opération idempotente), puis chaque fiche Markdown est découpée en chunks d'environ 500 caractères avec 50 de chevauchement.
Chaque chunk reçoit les métadonnées `place_id`, `place_name`, `quartier`, `category`, est converti en embedding
(`RETRIEVAL_DOCUMENT`) et stocké dans ChromaDB.

**Question** (`RAGService.ask`) : la question est convertie en embedding (`RETRIEVAL_QUERY`), puis ChromaDB renvoie les
3 chunks les plus proches (avec filtre `where` si quartier ou catégorie). Les horaires et tarifs exacts sont ajoutés depuis
la table `places`. Un prompt strict est envoyé à Gemini, puis la question et la réponse (avec ses sources) sont sauvegardées.

**Mesures anti-hallucination** :

1. Le prompt impose de répondre uniquement à partir du contexte et d'avouer poliment l'absence d'information.
2. Le contexte, l'historique et la question sont traités comme des données (limite les injections de prompt).
3. Un seuil `RAG_MAX_DISTANCE` écarte les extraits peu pertinents.
4. Sans extrait pertinent, une réponse fixe est renvoyée **sans appel au LLM**.
5. Horaires et tarifs proviennent de la base SQL, jamais d'une génération libre.
6. Température basse (0.2).

## Données et fiabilité

Le dataset a été rédigé pour ce projet. Les informations historiques ont été recoupées avec des sources publiques ;
**les horaires, tarifs et coordonnées GPS sont indicatifs** (mentions « à confirmer sur place »). Ils changent souvent :
à vérifier avant toute démonstration ou usage réel. Les questions des utilisateurs sont envoyées à l'API Gemini
(Google) pour générer les réponses.

## Sécurité

- Mots de passe hachés avec bcrypt (72 octets maximum) ; JWT signés (HS256) avec expiration.
- Aucun secret en dur : tout passe par `.env`, exclu de Git et de l'image Docker.
- Chaque conversation n'est accessible qu'à son propriétaire (404 sinon).
- `CORS_ORIGINS=*` convient au développement : à restreindre en production.

## Limites connues et pistes d'amélioration

- **Questions de suivi elliptiques :** la recherche vectorielle se base sur la question seule (« et ses horaires ? » peut manquer de contexte). Piste : reformuler la question à partir de l'historique avant la recherche.
- **Itinéraires multi-étapes (`q08`) :** le *naive RAG* (top 3 chunks) peine sur les parcours combinant plusieurs monuments. Piste : décomposition de requête (*query decomposition*) ou *multi-hop RAG* avec reranking.
- **Calibration et jeu de test :** le seuil `RAG_MAX_DISTANCE` est à calibrer sur davantage de données, et le benchmark RAGAS peut être étendu avec un test dédié d'abstention (questions hors sujet) et un modèle juge distinct.
- **Audio-guide :** la voix de lecture dépend des voix installées sur le téléphone (le darija est lu avec une voix arabe générique).
- **Infrastructure :** pas de jeton de rafraîchissement, de limitation de débit ni de migrations (Alembic) : `create_all` suffit pour ce projet.
- **Autres pistes :** cache des réponses, mode hors-ligne, cartes interactives.

## Diagrammes PlantUML

Ouvrir les fichiers de `docs/` avec l'extension PlantUML de VS Code, sur plantuml.com, ou en ligne de commande :

```bash
java -jar plantuml.jar docs/*.puml
```

## Licence

Projet à usage académique.