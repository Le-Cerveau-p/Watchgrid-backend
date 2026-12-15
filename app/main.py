from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .database import Base, engine
from .models import *  # noqa: F401,F403
from .routes.admin import router as admin_router
from .routes.auth import router as auth_router
from .routes.movie_requests import router as movie_requests_router
from .routes.notifications import router as notifications_router
from .routes.movies import router as movies_router
from .routes.recommendations import router as recommendations_router
from .routes.reviews import router as reviews_router
from .routes.search import router as search_router
from .routes.users import router as users_router
from .services.artifact_store import ArtifactStore
from .observability import configure_logging, request_logging_middleware

settings = get_settings()
configure_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.auto_create_tables:
        Base.metadata.create_all(bind=engine)

    try:
        app.state.artifact_store = ArtifactStore.load(settings)
    except (FileNotFoundError, OSError, ValueError) as exc:
        # The API and database can start before optional recommendation artifacts
        # are imported/generated in a fresh development environment.
        app.state.artifact_store = None
        import logging

        logging.getLogger("watchgrid").warning("recommendation_artifacts_unavailable: %s", type(exc).__name__)
    yield


app = FastAPI(title="MovieRec API", version="1.0.0", lifespan=lifespan)
app.middleware("http")(request_logging_middleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(users_router)
app.include_router(movies_router)
app.include_router(recommendations_router)
app.include_router(search_router)
app.include_router(movie_requests_router)
app.include_router(notifications_router)
app.include_router(reviews_router)
app.include_router(admin_router)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "artifacts_dir": str(app.state.artifact_store.artifacts_dir),
    }


@app.get("/")
def root():
    return {"message": "MovieRec API"}
