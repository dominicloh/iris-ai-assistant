"""Where Iris's knowledge base comes from.

KB_SOURCE=local    (default) read backend/kb.json, or kb.example.json if kb.json does not exist.
                   Edits to the file are picked up automatically.
KB_SOURCE=storage  download the file from a PRIVATE Supabase Storage bucket, once, when the
                   server starts. Used in production, where kb.json is not in Git.

Storage needs a server-side key (SUPABASE_SECRET_KEY). That key bypasses every database rule,
so it lives only in the backend's environment variables, never in the frontend or in Git.
"""

import json
import logging
import os
from pathlib import Path

import httpx

import images

HERE = Path(__file__).parent
log = logging.getLogger("iris")
_client = httpx.Client(timeout=30)

_remote_records: list[dict] | None = None             # cached for the life of the server
_local_cache: tuple[Path, float, list[dict]] | None = None  # (file, modified-time, records)


class KbError(Exception):
    """The knowledge base could not be loaded (the reason is logged, not shown to users)."""


def _parse(text: str, origin: str) -> list[dict]:
    try:
        records = json.loads(text)["records"]
        for record in records:
            record["id"], record["title"], record["text"]  # all three must exist
            record["images"] = images.parse_list(record.get("images"), record["id"])  # optional pictures
    except (ValueError, KeyError, TypeError) as exc:
        raise KbError(f"{origin} is not a valid knowledge base file ({type(exc).__name__})") from exc
    return records


def _from_storage() -> list[dict]:
    url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    secret = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    bucket = os.getenv("KB_BUCKET", "iris-kb").strip()
    name = os.getenv("KB_OBJECT", "kb.json").strip()
    if not url or not secret:
        raise KbError("KB_SOURCE=storage needs SUPABASE_URL and SUPABASE_SECRET_KEY")
    try:
        # Secret keys go in the apikey header only (they are not login tokens).
        response = _client.get(f"{url}/storage/v1/object/{bucket}/{name}", headers={"apikey": secret})
    except httpx.HTTPError as exc:
        raise KbError("could not reach Supabase Storage") from exc
    if response.status_code != 200:
        raise KbError(f"Supabase Storage returned HTTP {response.status_code} for {bucket}/{name}")
    return _parse(response.text, f"{bucket}/{name}")


def _from_local() -> list[dict]:
    global _local_cache
    path = HERE / "kb.json"
    if not path.exists():
        path = HERE / "kb.example.json"
    try:
        modified = path.stat().st_mtime
        if _local_cache and _local_cache[:2] == (path, modified):
            return _local_cache[2]
        records = _parse(path.read_text(encoding="utf-8"), path.name)
    except OSError as exc:
        raise KbError(f"could not read {path.name}") from exc
    _local_cache = (path, modified, records)
    return records


def get_records() -> list[dict]:
    global _remote_records
    if os.getenv("KB_SOURCE", "local").strip().lower() == "storage":
        if _remote_records is None:
            _remote_records = _from_storage()
            log.warning("knowledge base loaded from Supabase Storage: %d records", len(_remote_records))
        return _remote_records
    return _from_local()


def reload() -> None:
    """Forget the cached copy so the next question downloads it again."""
    global _remote_records, _local_cache
    _remote_records, _local_cache = None, None
