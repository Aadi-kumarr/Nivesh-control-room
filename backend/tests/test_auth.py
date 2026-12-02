"""Login: every /api/ route needs the hub session, and each user has their own data.

These tests do not override get_db, so they go through the real login check. Tokens are
signed the way hub/server/session.mjs signs them."""
import base64
import hashlib
import hmac
import json
import time

import mongomock
import pytest
from fastapi.testclient import TestClient

from app import backups, db as db_module
from app.main import app

SECRET = "s" * 40
FIRST = "11111111-1111-4111-8111-111111111111"
SECOND = "22222222-2222-4222-8222-222222222222"
INSTRUMENT = {"asset_class": "indian-equities", "name": "TESTCO", "price_source": "manual",
              "manual_price_inr": 50}


def token(user_id, first=False, secret=SECRET, ttl=3600):
    def b64(raw):
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
    now = int(time.time())
    payload = b64(json.dumps({"sub": user_id, "first": first, "iat": now, "exp": now + ttl}).encode())
    sig = b64(hmac.new(secret.encode(), payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{sig}"


@pytest.fixture
def api(monkeypatch, tmp_path):
    mongo = mongomock.MongoClient()
    monkeypatch.setattr(db_module, "_client", lambda: mongo)
    monkeypatch.setenv("AUTH_SECRET", SECRET)
    monkeypatch.setattr(backups, "BACKUP_ROOT", tmp_path / "backups")
    db_module._ready.clear()
    original = mongo["nivesh_test"]
    original.settings.insert_one({"_id": "portfolio", "cash_inr": 0})
    from app import profiles
    profiles.migrate(original)  # the pre-login data: one profile, like the real database
    yield mongo

    db_module._ready.clear()


def client_for(user_id=None, first=False, **kw):
    c = TestClient(app)
    if user_id:
        c.cookies.set("hub_session", token(user_id, first, **kw))
    return c


def test_api_needs_a_session(api):
    for path in ("/api/portfolio", "/api/instruments", "/api/profiles", "/api/backups", "/api/fx"):
        assert client_for().get(path).status_code == 401, path
    assert client_for().post("/api/instruments", json=INSTRUMENT).status_code == 401


def test_health_and_frontend_stay_open(api):
    assert client_for().get("/api/health").status_code == 200
    assert client_for().get("/").status_code != 401


@pytest.mark.parametrize("bad", ["", "garbage", "a.b", "x" * 10 + "." + "y" * 10])
def test_malformed_tokens_are_rejected(api, bad):
    c = TestClient(app)
    c.cookies.set("hub_session", bad)
    assert c.get("/api/instruments").status_code == 401


def test_forged_and_expired_tokens_are_rejected(api):
    assert client_for(FIRST, True, secret="z" * 40).get("/api/instruments").status_code == 401
    assert client_for(FIRST, True, ttl=-10).get("/api/instruments").status_code == 401


def test_tampered_payload_is_rejected(api):
    payload, sig = token(SECOND).split(".")
    forged = base64.urlsafe_b64encode(json.dumps(
        {"sub": FIRST, "first": True, "exp": int(time.time()) + 999}).encode()).rstrip(b"=").decode()
    c = TestClient(app)
    c.cookies.set("hub_session", f"{forged}.{sig}")
    assert c.get("/api/instruments").status_code == 401


def test_first_account_sees_the_original_data(api):
    first = client_for(FIRST, first=True)
    assert first.post("/api/instruments", json=INSTRUMENT).status_code == 201
    assert api["nivesh_test"].instruments.count_documents({}) == 1
    profiles = first.get("/api/profiles").json()["profiles"]
    assert [p["name"] for p in profiles] == ["Aditya"]  # the existing profile


def test_new_account_starts_empty_and_cannot_see_the_first(api):
    client_for(FIRST, first=True).post("/api/instruments", json=INSTRUMENT)
    second = client_for(SECOND)
    assert second.get("/api/instruments").json() == {"instruments": []}
    profiles = second.get("/api/profiles").json()["profiles"]
    assert [p["name"] for p in profiles] == ["Me"]
    assert second.get("/api/portfolio").status_code == 200
    assert f"nivesh_test_u_{SECOND}" in api.list_database_names()


def test_accounts_cannot_touch_each_others_data(api):
    first, second = client_for(FIRST, first=True), client_for(SECOND)
    mine = first.post("/api/instruments", json=INSTRUMENT).json()["instrument"]["id"]
    assert second.get(f"/api/instruments/{mine}").status_code == 404
    assert second.patch(f"/api/instruments/{mine}", json={"name": "HACKED"}).status_code == 404
    assert second.delete(f"/api/instruments/{mine}").status_code == 404
    # the same name is fine for another user: their lists are separate
    assert second.post("/api/instruments", json=INSTRUMENT).status_code == 201
    assert api["nivesh_test"].instruments.count_documents({}) == 1


def test_backups_are_kept_per_account(api, tmp_path):
    first, second = client_for(FIRST, first=True), client_for(SECOND)
    first.post("/api/instruments", json=INSTRUMENT)  # 1 snapshot for the first account
    second.post("/api/instruments", json=INSTRUMENT)  # 2 for the second
    second.put("/api/cash", json={"cash_inr": 5})
    root = tmp_path / "backups"
    assert len(list((root / "auto").glob("*.json"))) == 1
    assert len(list((root / f"nivesh_test_u_{SECOND}" / "auto").glob("*.json"))) == 2
    # each account's list shows only its own snapshots
    assert len(first.get("/api/backups").json()["auto"]) == 1
    assert len(second.get("/api/backups").json()["auto"]) == 2
