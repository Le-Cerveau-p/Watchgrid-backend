from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import joblib

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.import_movies import build_movie_payload, parse_list


def test_parse_list_and_payload_builder(tmp_path):
    title_lookup = {"inception": 7}
    row = {
        "title": "Inception",
        "overview": "A mind-bending thriller.",
        "release_year": "2010",
        "rating": "8.8",
        "vote_count": "1000",
        "runtime": "148",
        "director": "Christopher Nolan",
        "writer": '["Christopher Nolan"]',
        "cast": "Leonardo DiCaprio|Joseph Gordon-Levitt",
        "genres": "Sci-Fi|Thriller",
        "poster": "poster.jpg",
        "backdrop": "backdrop.jpg",
        "imdbId": "tt1375666",
        "movieId": "157",
        "id": "27205",
    }
    payload = build_movie_payload(row, title_lookup)
    assert payload is not None
    assert payload["title"] == "Inception"
    assert payload["release_year"] == 2010
    assert payload["embedding_row"] == 7
    assert payload["tmdb_id"] == "27205"
    assert payload["movielens_id"] == 157
    assert parse_list("A|B|C") == ["A", "B", "C"]
