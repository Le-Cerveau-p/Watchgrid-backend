from typing import Any

from pydantic import BaseModel, ConfigDict

from .movie import MovieRead


class RecommendationItem(BaseModel):
    movie: MovieRead
    content_score: float
    collaborative_score: float
    score: float
    recommendation_type: str


class RecommendationResponse(BaseModel):
    items: list[RecommendationItem]
    total: int


class SearchResponse(BaseModel):
    items: list[dict[str, Any]]
    total: int
    limit: int
    offset: int
    query: str
    search_type: str
