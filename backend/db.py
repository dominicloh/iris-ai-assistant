"""Talk to the Supabase database on behalf of the signed-in user.

Every call sends TWO things:
  apikey:        your publishable key (identifies the project; it is public)
  Authorization: the USER's own token (identifies the person)
Postgres then applies Row Level Security using that token, so a query can only ever
see or change the rows belonging to that user, even if this code had a bug.
"""

import os
from datetime import datetime, timedelta, timezone

import httpx


# One shared client keeps the secure connection to Supabase open between calls (much faster).
_client = httpx.Client(timeout=10)


class DbError(Exception):
    """Something went wrong talking to the database (details are logged, not shown to users)."""


def _config() -> tuple[str, str]:
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()
    if not url or not key:
        raise DbError("SUPABASE_URL or SUPABASE_PUBLISHABLE_KEY is missing")
    return f"{url}/rest/v1", key


def _call(method: str, table: str, token: str, *, params=None, json=None, returning: bool = False):
    base, key = _config()
    headers = {"apikey": key, "Authorization": f"Bearer {token}"}
    if returning:
        headers["Prefer"] = "return=representation"  # ask the database to send the saved row back
    try:
        response = _client.request(method, f"{base}/{table}", headers=headers, params=params, json=json)
    except httpx.HTTPError as exc:
        raise DbError("could not reach the database") from exc
    if response.status_code >= 400:
        raise DbError(f"database returned HTTP {response.status_code}")
    return response.json() if response.content else None


def create_conversation(token: str, title: str, conversation_id: str | None = None) -> dict:
    # user_id is filled in by the database itself (default auth.uid()).
    row = {"title": title, **({"id": conversation_id} if conversation_id else {})}
    return _call("POST", "conversations", token, json=row, returning=True)[0]


def get_conversation(token: str, conversation_id: str) -> dict | None:
    """None means "does not exist OR is not yours": Row Level Security hides other people's rows."""
    rows = _call("GET", "conversations", token, params={"id": f"eq.{conversation_id}", "select": "id,title"})
    return rows[0] if rows else None


def list_conversations(token: str) -> list[dict]:
    return _call("GET", "conversations", token,
                 params={"select": "id,title,updated_at", "order": "updated_at.desc", "limit": "50"})


def list_messages(token: str, conversation_id: str) -> list[dict]:
    return _call("GET", "messages", token,
                 params={"conversation_id": f"eq.{conversation_id}",
                         "select": "role,content,meta,created_at", "order": "created_at.asc"})


def save_exchange(token: str, conversation_id: str, question: str, answer: str, meta: dict) -> None:
    """Store one question + its answer. Explicit timestamps keep the two in the right order."""
    now = datetime.now(timezone.utc)
    rows = [
        {"conversation_id": conversation_id, "role": "user", "content": question, "meta": {},
         "created_at": now.isoformat()},
        {"conversation_id": conversation_id, "role": "assistant", "content": answer, "meta": meta,
         "created_at": (now + timedelta(milliseconds=1)).isoformat()},
    ]
    _call("POST", "messages", token, json=rows)
    _call("PATCH", "conversations", token, params={"id": f"eq.{conversation_id}"},
          json={"updated_at": (now + timedelta(milliseconds=1)).isoformat()})


def delete_conversation(token: str, conversation_id: str) -> None:
    _call("DELETE", "conversations", token, params={"id": f"eq.{conversation_id}"})


def rename_conversation(token: str, conversation_id: str, title: str) -> dict | None:
    """None means "does not exist OR is not yours" (Row Level Security hides other people's rows)."""
    rows = _call("PATCH", "conversations", token, params={"id": f"eq.{conversation_id}"},
                 json={"title": title}, returning=True)
    return {"id": rows[0]["id"], "title": rows[0]["title"]} if rows else None
