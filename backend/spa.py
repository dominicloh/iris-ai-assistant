"""Serve the built React app from the same server as the API (one URL, no CORS needed)."""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse


def mount_frontend(app: FastAPI, dist: Path) -> bool:
    """If the built frontend exists, serve it. Call this AFTER all /api routes are defined."""
    dist = dist.resolve()
    index = dist / "index.html"
    if not index.is_file():
        return False  # local development: Vite serves the frontend instead

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found.")
        candidate = (dist / path).resolve()
        # Serve a real file (logo, JS, CSS) only if it is inside the build folder.
        if path and candidate.is_file() and dist in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index)  # any other address: the React app handles it

    return True
