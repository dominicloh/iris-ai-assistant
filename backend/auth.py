"""Check that a request comes from a signed-in Supabase user.

The browser sends the token Supabase gave it after sign-in:
    Authorization: Bearer <JWT>
We verify the token's signature with Supabase's PUBLIC key, so no secret is
needed here, and then trust the user ID inside it.
"""

import logging
import os

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient

# auto_error=False lets us return our own clear 401 message.
bearer_scheme = HTTPBearer(auto_error=False)

# Supabase signs tokens with an asymmetric key pair (ES256 by default; RS256 is also accepted).
ALLOWED_ALGORITHMS = ["ES256", "RS256"]

_jwks_client: PyJWKClient | None = None


def supabase_url() -> str:
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    if not url:
        raise HTTPException(status_code=503, detail="Server is missing SUPABASE_URL.")
    return url


def jwks_client() -> PyJWKClient:
    """Fetch Supabase's public keys once, then reuse them (PyJWKClient caches)."""
    global _jwks_client
    if _jwks_client is None:
        _jwks_client = PyJWKClient(f"{supabase_url()}/auth/v1/.well-known/jwks.json")
    return _jwks_client


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict:
    """FastAPI dependency: returns {"id", "email"} or raises 401 before any OpenAI call."""
    if credentials is None:
        raise HTTPException(status_code=401, detail="Please sign in.")

    try:
        signing_key = jwks_client().get_signing_key_from_jwt(credentials.credentials)
        claims = jwt.decode(
            credentials.credentials,
            signing_key.key,
            algorithms=ALLOWED_ALGORITHMS,
            audience="authenticated",          # tokens meant for signed-in users
            issuer=f"{supabase_url()}/auth/v1",  # tokens issued by YOUR project
            leeway=30,  # tolerate small clock differences with Supabase
            options={"require": ["exp", "sub"]},
        )
    except jwt.PyJWKClientConnectionError as exc:
        raise HTTPException(status_code=503, detail="Could not reach the sign-in service.") from exc
    except jwt.PyJWTError as exc:
        logging.getLogger("iris").warning("token rejected: %s: %s", type(exc).__name__, exc)
        # Bad signature, expired, wrong audience/issuer, malformed... all the same to the caller.
        raise HTTPException(status_code=401, detail="Your session is invalid or has expired. Please sign in again.") from exc

    # The raw token is passed on so the database can apply its own per-user rules.
    return {"id": claims["sub"], "email": claims.get("email"), "token": credentials.credentials}
