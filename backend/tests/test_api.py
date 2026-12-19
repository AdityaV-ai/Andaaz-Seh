from __future__ import annotations

from urllib.parse import urlsplit

import pytest
from conftest import ALOO_GOBHI, FakeTranscriber
from fastapi.testclient import TestClient

from andaaz.adapters.transcribers import NoTranscriber
from andaaz.api.app import create_app


@pytest.fixture
def client(container_factory):
    return TestClient(create_app(container_factory(transcriber=FakeTranscriber())), raise_server_exceptions=False)


def test_config(client):
    cfg = client.get("/api/config").json()
    assert cfg["voice"] is True and cfg["max_audio_seconds"] == 300 and "audio/webm" in cfg["accepted_audio_types"]


def test_text_recipe_end_to_end(client):
    r = client.post("/api/recipes", json={"source": "text", "text": ALOO_GOBHI, "cook_name": "Dadi"})
    assert r.status_code == 201
    v = r.json()["recipe"]
    assert v["status"] == "READY" and v["title"] == "Aloo gobhi" and v["cook_name"] == "Dadi"
    assert v["transcript"] == ALOO_GOBHI and r.json()["upload"] is None
    assert v["pending_confirmations"] == sum(i["needs_confirmation"] for i in v["recipe"]["ingredients"]) > 0

    rid = v["recipe_id"]
    salt = next(i for i in v["recipe"]["ingredients"] if i["name"] == "Salt")
    p = client.patch(f"/api/recipes/{rid}", json={"confirmations": {salt["id"]: {"text": "1 tsp", "approx": {"min": 1, "max": 1, "unit": "tsp"}}}, "title": "Dadi's aloo gobhi"})
    assert p.status_code == 200
    assert p.json()["pending_confirmations"] == v["pending_confirmations"] - 1
    assert p.json()["title"] == "Dadi's aloo gobhi"

    book = client.get(f"/api/recipes?ids={rid},not-an-id").json()
    assert [b["recipe_id"] for b in book] == [rid] and book[0]["ingredient_count"] > 0


def test_audio_upload_through_local_signed_url(client):
    data = b"\x1aE\xdf\xa3fake-webm"
    r = client.post("/api/recipes", json={"source": "audio", "content_type": "audio/webm", "size_bytes": len(data)})
    assert r.status_code == 201
    body = r.json()
    rid, upload = body["recipe"]["recipe_id"], body["upload"]
    assert body["recipe"]["status"] == "UPLOADING" and upload["method"] == "PUT"

    early = client.post(f"/api/recipes/{rid}/uploaded")
    assert early.status_code == 422 and early.json()["code"] == "UPLOAD_MISSING"

    path = urlsplit(upload["url"])
    put = client.put(f"{path.path}?{path.query}", content=data, headers=upload["headers"])
    assert put.status_code == 204
    done = client.post(f"/api/recipes/{rid}/uploaded").json()
    assert done["status"] == "READY" and set(done["stage_times"]) >= {"UPLOADING", "TRANSCRIBING", "READY"}


def test_local_upload_rejects_tampering(client):
    r = client.post("/api/recipes", json={"source": "audio", "content_type": "audio/webm", "size_bytes": 4}).json()
    path = urlsplit(r["upload"]["url"])
    wrong_type = client.put(f"{path.path}?{path.query}", content=b"abcd", headers={"Content-Type": "audio/mpeg"})
    assert wrong_type.status_code == 403
    wrong_size = client.put(f"{path.path}?{path.query}", content=b"abcdef", headers=r["upload"]["headers"])
    assert wrong_size.status_code == 400
    bad_sig = client.put(f"{path.path}?{path.query.replace('sig=', 'sig=00')}", content=b"abcd", headers=r["upload"]["headers"])
    assert bad_sig.status_code == 403


@pytest.mark.parametrize("payload,code", [
    ({"source": "text", "text": "short"}, "TEXT_TOO_SHORT"),
    ({"source": "audio", "content_type": "image/png", "size_bytes": 10}, "UNSUPPORTED_AUDIO"),
    ({"source": "video"}, "INVALID_REQUEST"),
    ({"source": "text", "text": ALOO_GOBHI, "extra": 1}, "INVALID_REQUEST"),
])
def test_create_validation(client, payload, code):
    r = client.post("/api/recipes", json=payload)
    assert r.status_code == 422 and r.json()["code"] == code and r.json()["message"]


def test_not_found_and_bad_ids(client):
    assert client.get("/api/recipes/01aaaaaaaaaaaaaaaaaaaaaaaa").json()["code"] == "NOT_FOUND"
    assert client.get("/api/recipes/../../etc").status_code == 404
    assert client.patch("/api/recipes/DROP-TABLE", json={}).status_code == 404


def test_patch_rejects_unknown_fields_and_ids(client):
    rid = client.post("/api/recipes", json={"source": "text", "text": ALOO_GOBHI}).json()["recipe"]["recipe_id"]
    assert client.patch(f"/api/recipes/{rid}", json={"status": "READY"}).status_code == 422
    r = client.patch(f"/api/recipes/{rid}", json={"confirmations": {"i404": {"text": "1"}}})
    assert r.json()["code"] == "UNKNOWN_INGREDIENT"


def test_retry_conflict_when_ready(client):
    rid = client.post("/api/recipes", json={"source": "text", "text": ALOO_GOBHI}).json()["recipe"]["recipe_id"]
    r = client.post(f"/api/recipes/{rid}/retry")
    assert r.status_code == 409 and r.json()["code"] == "NOT_FAILED"


def test_voice_disabled_server(container_factory):
    c = TestClient(create_app(container_factory(transcriber=NoTranscriber())))
    assert c.get("/api/config").json()["voice"] is False
    r = c.post("/api/recipes", json={"source": "audio", "content_type": "audio/webm", "size_bytes": 10})
    assert r.json()["code"] == "VOICE_UNAVAILABLE"


def test_cors_allows_only_configured_origin(client):
    ok = client.options("/api/config", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    bad = client.options("/api/config", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in bad.headers


def test_unexpected_errors_are_hidden(container_factory, monkeypatch):
    container = container_factory()
    monkeypatch.setattr(container.service, "capabilities", lambda: 1 / 0)
    r = TestClient(create_app(container), raise_server_exceptions=False).get(
        "/api/config", headers={"Origin": "http://localhost:5173"}
    )
    assert r.status_code == 500 and r.json() == {"code": "SERVER_ERROR", "message": "Something went wrong on our side. Please try again."}
    # Regression (round 001 review): the 500 must carry CORS headers or a cross-origin browser can't read it.
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"
