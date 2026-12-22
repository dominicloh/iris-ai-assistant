"""Pictures that belong to knowledge-base records, kept in a PRIVATE Supabase Storage bucket.

A record lists its pictures like this (in kb.json):
    "images": [{"file": "printer-front-screws.png", "caption": "Printer front: the two large screws."}]

Only the file NAME is stored, in the record and in saved chats. When a picture is about to be shown,
the server asks Supabase for a short-lived signed link, so the bucket itself never has to be public.
Like the knowledge base download, this uses the server-side secret key, which stays on the backend.
"""

import logging
import os
import re

import httpx

log = logging.getLogger("iris")
_client = httpx.Client(timeout=10)

SAFE_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}\.(png|jpe?g|webp|gif)$", re.IGNORECASE)
MAX_PICTURES = 4            # per answer: keeps replies tidy and fast
LINK_SECONDS = 2 * 60 * 60  # how long a signed link keeps working


def parse_list(raw, record_id: str = "?") -> list[dict]:
    """Clean a record's "images" field. A bad entry is skipped and logged; it never breaks the knowledge base."""
    if raw in (None, []):
        return []
    if not isinstance(raw, list):
        log.warning("record %s: 'images' should be a list; ignoring it", record_id)
        return []
    cleaned = []
    for item in raw:
        file = item.get("file") if isinstance(item, dict) else None
        if not isinstance(file, str) or not SAFE_FILE.match(file):
            log.warning("record %s: skipped a picture with an unusable file name: %r", record_id, file)
            continue
        caption = item.get("caption", "")
        cleaned.append({"file": file, "caption": caption.strip()[:200] if isinstance(caption, str) else ""})
    return cleaned


def pick_for_sources(records: list[dict], source_ids: list[str], limit: int = MAX_PICTURES) -> list[dict]:
    """The pictures of the records an answer actually used, in order, without repeats."""
    by_id = {record["id"]: record for record in records}
    picked, seen = [], set()
    for source_id in source_ids:
        for item in by_id.get(source_id, {}).get("images", []):
            if item["file"] not in seen and len(picked) < limit:
                seen.add(item["file"])
                picked.append({"file": item["file"], "caption": item["caption"]})
    return picked


def sign(items: list[dict]) -> list[dict]:
    """Add a short-lived 'url' to each picture. A picture that cannot be signed is left out (the answer still works)."""
    items = [item for item in items if isinstance(item, dict) and SAFE_FILE.match(str(item.get("file", "")))]
    if not items:
        return []
    base = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    secret = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    bucket = os.getenv("IMAGE_BUCKET", "iris-images").strip()
    if not base or not secret:
        log.warning("pictures not shown: SUPABASE_URL or SUPABASE_SECRET_KEY is missing")
        return []
    files = list(dict.fromkeys(item["file"] for item in items))
    try:
        # One request signs every file. The secret key goes in the apikey header only.
        response = _client.post(f"{base}/storage/v1/object/sign/{bucket}", headers={"apikey": secret},
                                json={"expiresIn": LINK_SECONDS, "paths": files})
        response.raise_for_status()
        rows = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("pictures not shown: could not get links (%s)", type(exc).__name__)
        return []
    links = {}
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict) and row.get("signedURL") and not row.get("error"):
            links[row.get("path")] = f"{base}/storage/v1{row['signedURL']}"
        elif isinstance(row, dict):
            log.warning("picture %s was not found in bucket %s", row.get("path"), bucket)
    return [{"file": item["file"], "caption": item.get("caption", ""), "url": links[item["file"]]}
            for item in items if item["file"] in links]


def link_messages(messages: list[dict]) -> list[dict]:
    """For saved chats: swap each message's stored picture names for fresh signed links."""
    wanted = [item for message in messages
              for item in ((message.get("meta") or {}).get("images") or []) if isinstance(item, dict)]
    signed = {item["file"]: item for item in sign(wanted)}
    for message in messages:
        meta = message.get("meta")
        if isinstance(meta, dict) and meta.get("images"):
            meta["images"] = [signed[item["file"]] | {"caption": item.get("caption", "")}
                              for item in meta["images"]
                              if isinstance(item, dict) and item.get("file") in signed]
    return messages
