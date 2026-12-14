from fastapi import APIRouter, Depends
from sqlalchemy import cast, func, select, String
from sqlalchemy.orm import Session

from ..dependencies import get_artifact_store, get_db_session, get_optional_current_user
from ..schemas.recommendation import SearchResponse
from ..models import Movie
from ..services.movie_service import _json_list
from ..services.search import SearchService

router = APIRouter(prefix="/api/search", tags=["search"])


@router.get("/suggestions")
def suggestions(kind: str, q: str, limit: int = 8, db: Session = Depends(get_db_session)):
    needle = q.strip().lower()
    if len(needle) < 2 or kind not in {"director", "cast"}:
        return {"items": []}
    safe_limit = min(max(limit, 1), 50)
    if kind == "director":
        values = db.scalars(
            select(Movie.director)
            .where(Movie.director.is_not(None), func.lower(Movie.director).like(f"%{needle}%"))
            .distinct()
            .limit(200)
        ).all()
        names = set()
        for value in values:
            names.update(part.strip() for part in value.split(",") if part.strip())
        ranked = sorted(names, key=lambda name: (not name.lower().startswith(needle), name.lower()))
        return {"items": ranked[:safe_limit]}

    rows = db.scalars(
        select(Movie.cast)
        .where(Movie.cast.is_not(None), func.lower(cast(Movie.cast, String)).like(f"%{needle}%"))
        .limit(100)
    ).all()
    names = []
    seen = set()
    for value in rows:
        for name in _json_list(value):
            if needle in name.lower() and name not in seen:
                seen.add(name)
                names.append(name)
    names.sort(key=lambda name: (not name.lower().startswith(needle), name.lower()))
    return {"items": names[:safe_limit]}


def _response(items, total, limit, offset, query, search_type):
    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "query": query,
        "search_type": search_type,
    }


@router.get("")
def search(
    q: str,
    limit: int = 20,
    offset: int = 0,
    db: Session = Depends(get_db_session),
    artifacts=Depends(get_artifact_store),
    current_user=Depends(get_optional_current_user),
):
    service = SearchService(db, artifacts)
    items, total = service.general_search(q, limit=min(limit, 100), offset=max(offset, 0), user_id=current_user.id if current_user else None)
    return _response(items, total, limit, offset, q, "general")


@router.get("/semantic")
def semantic_search(
    q: str,
    limit: int = 20,
    offset: int = 0,
    db: Session = Depends(get_db_session),
    artifacts=Depends(get_artifact_store),
    current_user=Depends(get_optional_current_user),
):
    service = SearchService(db, artifacts)
    items, total = service.semantic_search(q, limit=min(limit, 100), offset=max(offset, 0), user_id=current_user.id if current_user else None)
    return _response(items, total, limit, offset, q, "semantic")


@router.get("/title")
def title_search(q: str, limit: int = 20, offset: int = 0, db: Session = Depends(get_db_session), artifacts=Depends(get_artifact_store), current_user=Depends(get_optional_current_user)):
    service = SearchService(db, artifacts)
    items, total = service.title_search(q, limit=min(limit, 100), offset=max(offset, 0), user_id=current_user.id if current_user else None)
    return _response(items, total, limit, offset, q, "title")


@router.get("/genre")
def genre_search(q: str, limit: int = 20, offset: int = 0, db: Session = Depends(get_db_session), artifacts=Depends(get_artifact_store), current_user=Depends(get_optional_current_user)):
    service = SearchService(db, artifacts)
    items, total = service.genre_search(q, limit=min(limit, 100), offset=max(offset, 0), user_id=current_user.id if current_user else None)
    return _response(items, total, limit, offset, q, "genre")


@router.get("/director")
def director_search(q: str, limit: int = 20, offset: int = 0, db: Session = Depends(get_db_session), artifacts=Depends(get_artifact_store), current_user=Depends(get_optional_current_user)):
    service = SearchService(db, artifacts)
    items, total = service.director_search(q, limit=min(limit, 100), offset=max(offset, 0), user_id=current_user.id if current_user else None)
    return _response(items, total, limit, offset, q, "director")


@router.get("/cast")
def cast_search(q: str, limit: int = 20, offset: int = 0, db: Session = Depends(get_db_session), artifacts=Depends(get_artifact_store), current_user=Depends(get_optional_current_user)):
    service = SearchService(db, artifacts)
    items, total = service.cast_search(q, limit=min(limit, 100), offset=max(offset, 0), user_id=current_user.id if current_user else None)
    return _response(items, total, limit, offset, q, "cast")
