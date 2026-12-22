"""Pictures for records: cleaning, choosing, signing, and the chat/saved-chat endpoints (no Supabase needed)."""
import types

import httpx
import pytest
from fastapi.testclient import TestClient

import db
import images
import kb
import main
import rag
from test_auth import bearer, setup, token  # noqa: F401  (setup is an autouse fixture)

OWN = "11111111-1111-1111-1111-111111111111"
SIGNED = [{"path": "a.png", "signedURL": "/object/sign/iris-images/a.png?token=T", "error": None},
          {"path": "b.png", "signedURL": None, "error": "Object not found"}]


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_test")
    monkeypatch.delenv("IMAGE_BUCKET", raising=False)


def fake_post(seen, rows=SIGNED):
    def post(url, headers=None, json=None):
        seen.append((url, headers, json))
        return httpx.Response(200, json=rows, request=httpx.Request("POST", url))
    return post


def test_parse_list_keeps_good_entries_and_drops_unsafe_ones():
    raw = [{"file": "ok.png", "caption": " A caption "}, {"file": "../secret.png"}, {"file": "no extension"},
           {"file": "x.exe"}, "nonsense", {"caption": "no file"}, {"file": "p.JPG"}]
    assert images.parse_list(raw) == [{"file": "ok.png", "caption": "A caption"}, {"file": "p.JPG", "caption": ""}]
    assert images.parse_list(None) == [] and images.parse_list("oops") == []


def test_kb_records_get_cleaned_images():
    text = '{"records": [{"id": "A-1", "title": "t", "text": "x", "images": [{"file": "a.png", "caption": "c"}, {"file": "../no.png"}]},' \
           ' {"id": "A-2", "title": "t", "text": "x"}]}'
    records = kb._parse(text, "test")
    assert records[0]["images"] == [{"file": "a.png", "caption": "c"}] and records[1]["images"] == []


def test_pick_follows_source_order_without_repeats_and_has_a_limit():
    records = [{"id": "A", "images": [{"file": "1.png", "caption": ""}, {"file": "2.png", "caption": ""}]},
               {"id": "B", "images": [{"file": "2.png", "caption": ""}, {"file": "3.png", "caption": ""}]},
               {"id": "C", "images": [{"file": "4.png", "caption": ""}, {"file": "5.png", "caption": ""}]},
               {"id": "D"}]
    assert [i["file"] for i in images.pick_for_sources(records, ["B", "A", "D", "ZZZ"])] == ["2.png", "3.png", "1.png"]
    assert len(images.pick_for_sources(records, ["A", "B", "C"])) == images.MAX_PICTURES
    assert images.pick_for_sources(records, []) == []


def test_sign_builds_urls_uses_secret_key_header_only_and_skips_failures(monkeypatch):
    seen = []
    monkeypatch.setattr(images._client, "post", fake_post(seen))
    out = images.sign([{"file": "a.png", "caption": "A"}, {"file": "b.png", "caption": "B"}])
    assert out == [{"file": "a.png", "caption": "A",
                    "url": "https://example.supabase.co/storage/v1/object/sign/iris-images/a.png?token=T"}]
    url, headers, body = seen[0]
    assert url == "https://example.supabase.co/storage/v1/object/sign/iris-images"
    assert headers == {"apikey": "sb_secret_test"} and body["paths"] == ["a.png", "b.png"] and body["expiresIn"] > 0


def test_sign_never_signs_unsafe_names_and_skips_the_request_when_nothing_to_sign(monkeypatch):
    seen = []
    monkeypatch.setattr(images._client, "post", fake_post(seen))
    assert images.sign([{"file": "../../etc/passwd"}, {"file": "x/y.png"}]) == [] and images.sign([]) == []
    assert seen == []


def test_sign_failures_return_no_pictures_instead_of_crashing(monkeypatch):
    def boom(*a, **k): raise httpx.ConnectError("down")
    monkeypatch.setattr(images._client, "post", boom)
    assert images.sign([{"file": "a.png", "caption": ""}]) == []
    monkeypatch.setattr(images._client, "post", lambda *a, **k: httpx.Response(500, request=httpx.Request("POST", "http://x")))
    assert images.sign([{"file": "a.png", "caption": ""}]) == []
    monkeypatch.delenv("SUPABASE_SECRET_KEY")
    assert images.sign([{"file": "a.png", "caption": ""}]) == []


def test_link_messages_signs_saved_pictures_and_leaves_other_messages_alone(monkeypatch):
    monkeypatch.setattr(images._client, "post", fake_post([]))
    messages = [{"role": "user", "content": "hi", "meta": {}},
                {"role": "assistant", "content": "x", "meta": {"images": [{"file": "a.png", "caption": "A"}, {"file": "b.png", "caption": "B"}]}}]
    out = images.link_messages(messages)
    assert out[0]["meta"] == {} and [i["file"] for i in out[1]["meta"]["images"]] == ["a.png"]
    assert out[1]["meta"]["images"][0]["caption"] == "A" and out[1]["meta"]["images"][0]["url"].startswith("https://")


def fake_answer(images_list):
    return lambda q, c, history=None: {
        "answer": "steps", "sources": ["KIOSK-1"], "answer_type": "record_based", "reply_style": "explanation",
        "record_points": [], "suggestions": [], "follow_up_question": "", "images": images_list}


def test_chat_returns_signed_pictures_of_cited_records_and_saves_only_names(monkeypatch):
    saved = []
    monkeypatch.setattr(main, "answer_question", fake_answer([{"file": "a.png", "caption": "A"}]))
    monkeypatch.setattr(images._client, "post", fake_post([]))
    monkeypatch.setattr(db, "create_conversation", lambda tok, title, cid=None: {"id": cid})
    monkeypatch.setattr(db, "save_exchange", lambda tok, cid, q, a, meta: saved.append(meta))
    r = TestClient(main.app).post("/api/chat", json={"question": "how?"}, headers=bearer(token()))
    assert r.status_code == 200
    assert r.json()["images"][0]["url"].startswith("https://example.supabase.co/storage/v1/object/sign/")
    assert saved[0]["images"] == [{"file": "a.png", "caption": "A"}]      # no link is stored in the database


def test_answer_still_works_when_pictures_cannot_be_signed(monkeypatch):
    monkeypatch.setattr(main, "answer_question", fake_answer([{"file": "a.png", "caption": "A"}]))
    monkeypatch.setattr(images, "sign", lambda items: [])
    monkeypatch.setattr(db, "create_conversation", lambda *a, **k: {})
    monkeypatch.setattr(db, "save_exchange", lambda *a, **k: None)
    r = TestClient(main.app).post("/api/chat", json={"question": "how?"}, headers=bearer(token()))
    assert r.status_code == 200 and r.json()["answer"] == "steps" and r.json()["images"] == []


def test_answers_without_pictures_have_an_empty_list(monkeypatch):
    monkeypatch.setattr(db, "create_conversation", lambda *a, **k: {})
    monkeypatch.setattr(db, "save_exchange", lambda *a, **k: None)
    r = TestClient(main.app).post("/api/chat", json={"question": "hello"}, headers=bearer(token()))
    assert r.status_code == 200 and r.json()["images"] == []


def test_rag_attaches_pictures_of_the_records_the_answer_cited(monkeypatch, tmp_path):
    records = [{"id": "KIOSK-1", "title": "t", "text": "x", "images": [{"file": "a.png", "caption": "A"}]},
               {"id": "KIOSK-2", "title": "u", "text": "y", "images": [{"file": "b.png", "caption": "B"}]}]

    class Client:
        embeddings = types.SimpleNamespace(create=lambda model, input: types.SimpleNamespace(
            data=[types.SimpleNamespace(embedding=[1.0, float(i)], index=i)
                  for i, _ in enumerate(input if isinstance(input, list) else [input])]))
        responses = types.SimpleNamespace(parse=lambda **kw: types.SimpleNamespace(output_parsed=rag.GroundedAnswer(
            answer_type="record_based", reply_style="explanation", answer="Do it (KIOSK-1).", record_points=[],
            suggestions=[], follow_up_question="", source_ids=["KIOSK-1", "NOT-A-RECORD"])))

    monkeypatch.setattr(rag, "load_records", lambda: records)
    monkeypatch.setattr(rag, "CACHE_FILE", tmp_path / "cache.json")
    rag._MEMORY_VECTORS.clear()
    result = rag.answer_question("how do I do it?", Client())
    assert result["sources"] == ["KIOSK-1"] and result["images"] == [{"file": "a.png", "caption": "A"}]
    assert "KIOSK-1" not in result["answer"]          # the record ID is kept out of the answer text


def test_opening_a_saved_chat_gives_fresh_links(monkeypatch):
    monkeypatch.setattr(images._client, "post", fake_post([]))
    monkeypatch.setattr(db, "get_conversation", lambda tok, cid: {"id": cid, "title": "t"})
    monkeypatch.setattr(db, "list_messages", lambda tok, cid: [
        {"role": "assistant", "content": "x", "meta": {"images": [{"file": "a.png", "caption": "A"}]}}])
    r = TestClient(main.app).get(f"/api/conversations/{OWN}", headers=bearer(token()))
    assert r.json()["messages"][0]["meta"]["images"][0]["url"].startswith("https://")


def test_walkthrough_answers_keep_their_ordered_steps_and_drop_ai_suggestions(monkeypatch, tmp_path):
    records = [{"id": "KIOSK-1", "title": "t", "text": "x", "images": []}]
    steps = [f"Step {n} (KIOSK-1)." for n in range(1, 8)]

    class Client:
        embeddings = types.SimpleNamespace(create=lambda model, input: types.SimpleNamespace(
            data=[types.SimpleNamespace(embedding=[1.0, float(i)], index=i)
                  for i, _ in enumerate(input if isinstance(input, list) else [input])]))
        responses = types.SimpleNamespace(parse=lambda **kw: types.SimpleNamespace(output_parsed=rag.GroundedAnswer(
            answer_type="record_based", reply_style="walkthrough", answer="Overview of the job.", record_points=steps,
            suggestions=["guess"], follow_up_question="Did it work?", source_ids=["KIOSK-1"])))

    monkeypatch.setattr(rag, "load_records", lambda: records)
    monkeypatch.setattr(rag, "CACHE_FILE", tmp_path / "cache.json")
    rag._MEMORY_VECTORS.clear()
    result = rag.answer_question("how do I remove the printer?", Client())
    assert result["reply_style"] == "walkthrough" and len(result["record_points"]) == 7
    assert result["record_points"][0] == "Step 1." and result["suggestions"] == []
    assert result["follow_up_question"] == "Did it work?"


def test_walkthrough_shows_pictures_of_only_the_best_matching_cited_record(monkeypatch, tmp_path):
    records = [{"id": "KIOSK-1", "title": "t", "text": "x", "images": [{"file": "a.png", "caption": ""}]},
               {"id": "KIOSK-2", "title": "u", "text": "y", "images": [{"file": "b.png", "caption": ""}]}]

    def client(style):
        class Client:
            embeddings = types.SimpleNamespace(create=lambda model, input: types.SimpleNamespace(
                data=[types.SimpleNamespace(embedding=[1.0, float(i)], index=i)
                      for i, _ in enumerate(input if isinstance(input, list) else [input])]))
            responses = types.SimpleNamespace(parse=lambda **kw: types.SimpleNamespace(output_parsed=rag.GroundedAnswer(
                answer_type="record_based", reply_style=style, answer="Overview.", record_points=["One.", "Two."],
                suggestions=[], follow_up_question="", source_ids=["KIOSK-2", "KIOSK-1"])))   # cites BOTH
        return Client()

    monkeypatch.setattr(rag, "load_records", lambda: records)
    monkeypatch.setattr(rag, "CACHE_FILE", tmp_path / "cache.json")
    rag._MEMORY_VECTORS.clear()
    how_to = rag.answer_question("how do I do it?", client("walkthrough"))
    assert [i["file"] for i in how_to["images"]] == ["a.png"]            # KIOSK-1 ranks first; KIOSK-2 is left out
    other = rag.answer_question("what is it?", client("explanation"))
    assert sorted(i["file"] for i in other["images"]) == ["a.png", "b.png"]
