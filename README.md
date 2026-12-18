# WatchGrid Backend

The WatchGrid backend is a FastAPI service for movie discovery, authentication, user interactions, reviews, and personalized recommendations.

It combines a SQLite/SQLAlchemy data layer with shipped recommendation artifacts for semantic, collaborative, and popularity-based ranking.

## Features

- JWT-based registration, login, and authenticated user sessions
- Movie catalog lookup and title/semantic search
- Personalized hybrid recommendations
- Watched, liked, disliked, and watchlist interactions
- Movie reviews and comment management
- User notifications and movie requests
- Admin endpoints for user and catalog management
- Alembic database migrations
- Automated pytest coverage and Ruff linting

## Technology

- Python 3.12+
- FastAPI and Uvicorn
- SQLAlchemy and SQLite
- Alembic
- Pydantic Settings
- NumPy, scikit-learn, FAISS, and sentence-transformers
- Pytest, pytest-cov, and Ruff

## Project structure

```text
backend/
├── app/                  Application code
│   ├── models/           Database models
│   ├── routes/           HTTP API routes
│   ├── schemas/          Request and response schemas
│   └── services/         Recommendation and domain services
├── alembic/              Database migrations
├── scripts/              Data import and training utilities
├── tests/                Automated tests
├── .env.example          Local configuration template
└── requirements.txt      Python dependencies
```

The recommender expects model artifacts in the repository-level `Artifact/` directory by default. These large generated files are intentionally excluded from Git; provide them through release storage or another documented deployment artifact source.

## Local setup

From the `backend` directory:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Review `.env` before running the application. Never commit real secrets or production database credentials.

Run database migrations:

```powershell
alembic upgrade head
```

Start the API:

```powershell
uvicorn app.main:app --reload
```

The API is available at `http://localhost:8000`. Interactive API documentation is available at `/docs` and `/redoc`.

## Configuration

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | SQLAlchemy database URL; SQLite is the default |
| `REDIS_URL` | Optional Redis connection URL; leave blank to use the local fallback |
| `CACHE_TTL_SECONDS` | TTL for recommendation and popularity caches |
| `JWT_SECRET_KEY` | Secret used to sign access tokens |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access-token lifetime |
| `ARTIFACTS_DIR` | Recommendation artifact directory |
| `CORS_ORIGINS` | Comma-separated frontend origins |
| `AUTO_CREATE_TABLES` | Automatically create tables for local development |
| `SENTENCE_TRANSFORMER_MODEL` | Embedding model used by the recommender |
| `TMDB_API_KEY` | Optional TMDB key used by automatic movie discovery |
| `MOVIE_SYNC_MIN_VOTE_COUNT` | Minimum provider vote count for discovered movies |

## Import movie data

```powershell
python scripts/import_movies.py .\data\movies_clean.csv
```

The importer maintains `data/movie_import_index.json` to speed up later imports. If the database is recreated, remove or replace that index before importing again.

The full movie datasets and generated import index are intentionally excluded from Git because of their size. Keep a small fixture dataset for tests or obtain the full data through the project’s approved data source before importing.

## Testing and linting

Tests run without starting Uvicorn or the frontend:

```powershell
python -m pytest -q
python -m pytest -q --cov=app --cov-report=term-missing
python -m ruff check app tests scripts
```

GitHub Actions runs linting and tests automatically on pushes and pull requests.

## Observability

Requests emit structured JSON logs containing a correlation ID, HTTP method, path, status, and latency. Clients may send an `X-Request-ID` header; the API preserves it in the response. Recommendation endpoints also record completion time and failures without logging tokens, emails, query text, or recommendation payloads.

Run the deterministic evaluation baseline:

```powershell
python -m app.evaluation
```

This writes metrics to `evaluation/baseline.json`. The evaluation tests verify metric correctness and reproducibility; future model scores should be compared against the baseline as monitoring data rather than used as brittle pass/fail requirements.

## Automatic movie discovery

Set `TMDB_API_KEY` in `.env`, then run a discovery sync manually:

```powershell
python scripts/sync_movies.py --pages 1
```

Admins can also call `POST /api/admin/movies/sync?pages=1`. The sync is idempotent: TMDB IDs prevent duplicates, existing records are updated, and invalid records are skipped. A daily scheduler such as Cloudflare Cron or GitHub Actions can call the same backend command or protected admin endpoint later.

After a successful sync, the API queues one background content-index rebuild. The new release is built separately and becomes active only after completion; the previous release remains available if rebuilding fails. Check progress with `GET /api/admin/movies/sync/status`.

## Generate local movie embeddings

After importing movies, generate or rebuild the local FAISS content-search artifacts with:

```powershell
python scripts/generate_movie_embeddings.py --output-dir ..\Artifact\local-content
```

The command uses the configured `SENTENCE_TRANSFORMER_MODEL` (default: `all-MiniLM-L6-v2`) and writes the generated artifacts to the selected output directory. Do not commit the generated model files; they are excluded by the project `.gitignore`.

## API health check

Once the server is running, visit `http://localhost:8000/api/health`.

## Development notes

- Use Alembic migrations for schema changes.
- Keep recommendation logic in `app/services/` rather than route handlers.
- Add or update automated tests with every behavior change.
- Keep local databases, secrets, and generated files out of commits unless intentionally part of a release.
