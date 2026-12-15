from __future__ import annotations

import json
import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.observability import JsonFormatter, request_logging_middleware


def test_requests_return_and_preserve_correlation_id(client):
    response = client.get("/", headers={"X-Request-ID": "test-request-123"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "test-request-123"


def test_json_formatter_excludes_private_request_data():
    record = logging.LogRecord("watchgrid", logging.INFO, "", 0, "request_completed", (), None)
    record.request_id = "request-1"
    record.method = "GET"
    record.path = "/api/auth/me"
    record.status_code = 200
    record.duration_ms = 2.5

    payload = json.loads(JsonFormatter().format(record))

    assert payload["request_id"] == "request-1"
    assert "password" not in payload
    assert "token" not in payload
    assert "email" not in payload


def test_failed_requests_are_logged_with_request_id(caplog):
    app = FastAPI()

    @app.get("/failure")
    def failing_endpoint():
        raise RuntimeError("expected test failure")

    app.middleware("http")(request_logging_middleware)
    client = TestClient(app, raise_server_exceptions=False)

    root_logger = logging.getLogger("watchgrid")
    previous_propagation = root_logger.propagate
    root_logger.propagate = True
    try:
        with caplog.at_level("ERROR", logger="watchgrid"):
            response = client.get("/failure", headers={"X-Request-ID": "failure-123"})
    finally:
        root_logger.propagate = previous_propagation

    assert response.status_code == 500
    assert any(record.message == "request_failed" and record.request_id == "failure-123" for record in caplog.records)
