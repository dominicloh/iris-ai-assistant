"""Run: uv run pytest   (from backend/). Uses a throwaway key pair, so no real Supabase needed."""
import time
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

import auth
import main

URL = "https://example.supabase.co"
KEY = ec.generate_private_key(ec.SECP256R1())
OTHER_KEY = ec.generate_private_key(ec.SECP256R1())


class StubClient:
    def get_signing_key_from_jwt(self, token):
        class K: key = KEY.public_key()
        return K()


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", URL)
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setattr(auth, "_jwks_client", StubClient())
    monkeypatch.setattr(main, "answer_question", lambda q, c, history=None: {
        "answer": "ok", "sources": [], "answer_type": "general", "reply_style": "explanation",
        "record_points": [], "suggestions": [], "follow_up_question": ""})
    monkeypatch.setattr(main, "OpenAI", lambda: None)


def token(key=KEY, **over):
    claims = {"sub": "user-1", "email": "a@b.c", "aud": "authenticated",
              "iss": f"{URL}/auth/v1", "exp": int(time.time()) + 600}
    claims.update(over)
    return jwt.encode(claims, key, algorithm="ES256")


def post(headers=None):
    return TestClient(main.app).post("/api/chat", json={"question": "hi"}, headers=headers or {})


def bearer(t): return {"Authorization": f"Bearer {t}"}


def test_valid_token_allowed(): assert post(bearer(token())).status_code == 200
def test_no_token_rejected(): assert post().status_code == 401
def test_garbage_rejected(): assert post(bearer("nonsense")).status_code == 401
def test_expired_rejected(): assert post(bearer(token(exp=int(time.time()) - 120))).status_code == 401
def test_wrong_signature_rejected(): assert post(bearer(token(key=OTHER_KEY))).status_code == 401
def test_wrong_audience_rejected(): assert post(bearer(token(aud="anon"))).status_code == 401
def test_wrong_issuer_rejected(): assert post(bearer(token(iss="https://evil.example/auth/v1"))).status_code == 401
