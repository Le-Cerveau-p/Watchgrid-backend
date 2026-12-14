from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CommentCreate(BaseModel):
    comment: str = Field(min_length=1, max_length=4000)


class CommentUpdate(BaseModel):
    comment: str = Field(min_length=1, max_length=4000)


class CommentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: str
    movie_id: int
    comment: str
    created_at: datetime
    updated_at: datetime
    author_name: str | None = None
    author_avatar: str | None = None

