from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(default="sqlite:///./movierec.db", alias="DATABASE_URL")
    redis_url: str | None = Field(default=None, alias="REDIS_URL")
    cache_ttl_seconds: int = Field(default=300, alias="CACHE_TTL_SECONDS")
    jwt_secret_key: str = Field(default="change-me-now", alias="JWT_SECRET_KEY")
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    access_token_expire_minutes: int = Field(default=60 * 24, alias="ACCESS_TOKEN_EXPIRE_MINUTES")
    artifacts_dir: str = Field(default="../Artifact", alias="ARTIFACTS_DIR")
    movies_data_path: str = Field(default="../data/movies_clean.csv", alias="MOVIES_DATA_PATH")
    cors_origins: str = Field(default="http://localhost:5173,http://localhost:3000", alias="CORS_ORIGINS")
    sentence_transformer_model: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2",
        alias="SENTENCE_TRANSFORMER_MODEL",
    )
    tmdb_api_key: str | None = Field(default=None, alias="TMDB_API_KEY")
    tmdb_base_url: str = Field(default="https://api.themoviedb.org/3", alias="TMDB_BASE_URL")
    tmdb_language: str = Field(default="en-US", alias="TMDB_LANGUAGE")
    movie_sync_min_vote_count: int = Field(default=25, alias="MOVIE_SYNC_MIN_VOTE_COUNT")
    auto_create_tables: bool = Field(default=False, alias="AUTO_CREATE_TABLES")
    recommendation_collaborative_weight: float = Field(default=0.50, alias="RECOMMENDATION_COLLABORATIVE_WEIGHT")
    recommendation_content_weight: float = Field(default=0.35, alias="RECOMMENDATION_CONTENT_WEIGHT")
    recommendation_popularity_weight: float = Field(default=0.15, alias="RECOMMENDATION_POPULARITY_WEIGHT")
    recommendation_genre_weight: float = Field(default=0.10, alias="RECOMMENDATION_GENRE_WEIGHT")
    recommendation_stale_minutes: int = Field(default=60 * 24, alias="RECOMMENDATION_STALE_MINUTES")
    recommendation_model_version: str = Field(default="hybrid-v1", alias="RECOMMENDATION_MODEL_VERSION")
    recommendation_min_collaborative_signals: int = Field(default=2, alias="RECOMMENDATION_MIN_COLLABORATIVE_SIGNALS")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def project_root(self) -> Path:
        return Path(__file__).resolve().parents[2]

    @property
    def backend_root(self) -> Path:
        return Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
