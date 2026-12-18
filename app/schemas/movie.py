from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field
from pydantic import field_validator


def _parse_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return []
        try:
            import json

            parsed = json.loads(stripped)
            if isinstance(parsed, list):
                return parsed
        except Exception:
            pass
        return [part.strip() for part in stripped.split("|") if part.strip()]
    return value


class MovieBase(BaseModel):
    title: str
    overview: str | None = None
    language: str | None = None
    release_year: int | None = None
    vote_average: float | None = None
    vote_count: int | None = None
    runtime: int | None = None
    director: str | None = None
    writer: list[str] = Field(default_factory=list)
    cast: list[str] = Field(default_factory=list)
    genres: list[str] = Field(default_factory=list)
    poster_path: str | None = None
    backdrop_path: str | None = None
    imdb_id: str | None = None
    tmdb_id: str | None = None
    movielens_id: int | None = None
    release_date: date | None = None
    embedding_row: int | None = None


class MovieRead(MovieBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime

    @field_validator("writer", "cast", "genres", mode="before")
    @classmethod
    def parse_string_lists(cls, value):
        return _parse_list(value)


class MovieListResponse(BaseModel):
    items: list[MovieRead]
    total: int
    limit: int
    offset: int


class MovieMutationResponse(BaseModel):
    movie: MovieRead


class MovieInteractionRequest(BaseModel):
    watched: bool | None = None
    liked: str | None = None
    rating: float | None = None
    in_list: bool | None = None
    recommend_similar: bool = False


class MovieRequestCreate(BaseModel):
    title: str
    release_year: int | None = None
    external_url: str | None = None
    director: str | None = None
    reason: str | None = None


class MovieRequestRead(MovieRequestCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: str
    status: str
    admin_note: str | None
    created_at: datetime
    updated_at: datetime
