import json

import httpx
import pytest

import kb
import main
from test_auth import bearer, setup, token  # noqa: F401  (setup is an autouse fixture)

GOOD = json.dumps({"records": [{"id": "A-1", "title": "t", "text": "x"}]})


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    kb.reload()
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    yield
    kb.reload()


def storage_env(monkeypatch):
    monkeypatch.setenv("KB_SOURCE", "storage")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_test")


def test_storage_download_uses_secret_key_only_and_caches(monkeypatch):
    storage_env(monkeypatch)
    seen = []

    def fake_get(url, headers=None):
        seen.append((url, headers))
        return httpx.Response(200, text=GOOD)

    monkeypatch.setattr(kb._client, "get", fake_get)
    assert kb.get_records()[0]["id"] == "A-1"
    assert kb.get_records()[0]["id"] == "A-1"          # second call served from memory
    assert len(seen) == 1
    assert seen[0][0] == "https://example.supabase.co/storage/v1/object/iris-kb/kb.json"
    assert seen[0][1] == {"apikey": "sb_secret_test"}


@pytest.mark.parametrize("response", [httpx.Response(404, text="nope"), httpx.Response(200, text="not json"),
                                      httpx.Response(200, text='{"records": [{"id": "x"}]}')])
def test_storage_problems_raise_kb_error(monkeypatch, response):
    storage_env(monkeypatch)
    monkeypatch.setattr(kb._client, "get", lambda url, headers=None: response)
    with pytest.raises(kb.KbError):
        kb.get_records()


def test_storage_without_secret_key_is_an_error(monkeypatch):
    monkeypatch.setenv("KB_SOURCE", "storage")
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    with pytest.raises(kb.KbError):
        kb.get_records()


def test_storage_never_silently_falls_back_to_the_example_file(monkeypatch):
    storage_env(monkeypatch)
    def down(url, headers=None): raise httpx.ConnectError("offline")
    monkeypatch.setattr(kb._client, "get", down)
    with pytest.raises(kb.KbError):
        kb.get_records()


def test_local_prefers_kb_json_then_example_and_notices_edits(monkeypatch, tmp_path):
    monkeypatch.setenv("KB_SOURCE", "local")
    monkeypatch.setattr(kb, "HERE", tmp_path)
    (tmp_path / "kb.example.json").write_text(GOOD)
    assert kb.get_records()[0]["id"] == "A-1"            # example used when kb.json is absent
    real = tmp_path / "kb.json"
    real.write_text(json.dumps({"records": [{"id": "REAL-1", "title": "t", "text": "x"}]}))
    assert kb.get_records()[0]["id"] == "REAL-1"          # kb.json wins as soon as it exists
    real.write_text(json.dumps({"records": [{"id": "REAL-2", "title": "t", "text": "x"}]}))
    import os; os.utime(real, (real.stat().st_atime, real.stat().st_mtime + 5))
    assert kb.get_records()[0]["id"] == "REAL-2"          # edits are picked up


def test_unavailable_kb_gives_503_in_chat(monkeypatch):
    from fastapi.testclient import TestClient
    def broken(*a, **k): raise kb.KbError("down")
    monkeypatch.setattr(main, "answer_question", broken)
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    r = TestClient(main.app).post("/api/chat", json={"question": "hi"}, headers=bearer(token()))
    assert r.status_code == 503 and "knowledge base" in r.json()["detail"]
