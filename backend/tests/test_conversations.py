"""Conversation endpoints, tested with a fake database (no Supabase needed)."""
from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient

import db
import main
from test_auth import bearer, setup, token  # noqa: F401  (setup is an autouse fixture)

OWN = "11111111-1111-1111-1111-111111111111"
OTHER = "22222222-2222-2222-2222-222222222222"


@pytest.fixture
def fake_db(monkeypatch):
    calls = {"saved": [], "tokens": []}

    def get_conversation(tok, cid):
        calls["tokens"].append(tok)
        return {"id": cid, "title": "t"} if cid == OWN else None  # others' rows are "invisible"

    monkeypatch.setattr(db, "get_conversation", get_conversation)
    monkeypatch.setattr(db, "create_conversation", lambda tok, title, cid=None: {"id": cid or OWN, "title": title})
    monkeypatch.setattr(db, "save_exchange", lambda tok, cid, q, a, meta: calls["saved"].append((cid, q, a, meta)))
    monkeypatch.setattr(db, "list_conversations", lambda tok: [{"id": OWN, "title": "t", "updated_at": "x"}])
    monkeypatch.setattr(db, "list_messages", lambda tok, cid: [{"role": "user", "content": "hi", "meta": {}}])
    monkeypatch.setattr(db, "delete_conversation", lambda tok, cid: calls.setdefault("deleted", cid))
    return calls


def client(): return TestClient(main.app)


def test_new_chat_creates_and_saves(fake_db):
    t = token()
    r = client().post("/api/chat", json={"question": "hello there"}, headers=bearer(t))
    new_id = r.json()["conversation_id"]
    assert r.status_code == 200 and UUID(new_id)          # the backend picked the ID itself
    cid, q, a, meta = fake_db["saved"][0]
    assert (cid, q, a) == (new_id, "hello there", "ok") and meta["answer_type"] == "general"


def test_continue_own_conversation(fake_db):
    r = client().post("/api/chat", json={"question": "more", "conversation_id": OWN}, headers=bearer(token()))
    assert r.status_code == 200 and r.json()["conversation_id"] == OWN


def test_other_users_conversation_is_404_and_nothing_saved(fake_db):
    r = client().post("/api/chat", json={"question": "x", "conversation_id": OTHER}, headers=bearer(token()))
    assert r.status_code == 404 and fake_db["saved"] == []


def test_user_token_is_forwarded_to_database(fake_db):
    t = token()
    client().post("/api/chat", json={"question": "x", "conversation_id": OWN}, headers=bearer(t))
    assert fake_db["tokens"] == [t]


def test_list_get_delete_need_signin(fake_db):
    c = client()
    assert c.get("/api/conversations").status_code == 401
    assert c.get(f"/api/conversations/{OWN}").status_code == 401
    assert c.delete(f"/api/conversations/{OWN}").status_code == 401


def test_list_get_delete_work_when_signed_in(fake_db):
    c, h = client(), bearer(token())
    assert c.get("/api/conversations", headers=h).json()[0]["id"] == OWN
    assert c.get(f"/api/conversations/{OWN}", headers=h).json()["messages"][0]["content"] == "hi"
    assert c.get(f"/api/conversations/{OTHER}", headers=h).status_code == 404
    assert c.delete(f"/api/conversations/{OWN}", headers=h).status_code == 204
    assert c.get("/api/conversations/not-a-uuid", headers=h).status_code == 422


def test_db_failure_does_not_lose_the_answer(monkeypatch):
    def boom(*a, **k): raise db.DbError("down")
    monkeypatch.setattr(db, "create_conversation", boom)
    r = client().post("/api/chat", json={"question": "hello"}, headers=bearer(token()))
    assert r.status_code == 200 and r.json()["answer"] == "ok"


def test_db_sends_both_apikey_and_user_token(monkeypatch):
    seen = {}

    def fake_request(method, url, headers=None, params=None, json=None):
        seen.update(method=method, url=url, headers=headers, params=params)
        return httpx.Response(200, json=[{"id": OWN, "title": "t"}])

    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test")
    monkeypatch.setattr(db._client, "request", fake_request)
    assert db.get_conversation("USERJWT", OWN)["id"] == OWN
    assert seen["headers"] == {"apikey": "sb_publishable_test", "Authorization": "Bearer USERJWT"}
    assert seen["url"].endswith("/rest/v1/conversations") and seen["params"]["id"] == f"eq.{OWN}"


def test_bulk_insert_rows_have_identical_keys(monkeypatch):
    """PostgREST rejects a bulk insert whose rows have different keys (HTTP 400)."""
    sent = []

    def fake_request(method, url, headers=None, params=None, json=None):
        sent.append(json)
        return httpx.Response(204)

    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "k")
    monkeypatch.setattr(db._client, "request", fake_request)
    db.save_exchange("T", OWN, "q", "a", {"sources": []})
    rows = sent[0]
    assert len(rows) == 2 and set(rows[0]) == set(rows[1])


def test_small_clock_skew_is_tolerated(fake_db):
    import time
    r = client().post("/api/chat", json={"question": "x"}, headers=bearer(token(iat=int(time.time()) + 10)))
    assert r.status_code == 200
