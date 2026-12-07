# ---- Stage 1: build the React app ------------------------------------------------
FROM node:22-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# These two PUBLIC values get baked into the website at build time (Vite reads VITE_* then).
# Railway passes service variables with these names into the build because of the ARG lines.
ARG VITE_SUPABASE_URL
ARG VITE_SUPABASE_PUBLISHABLE_KEY
RUN npm run build

# ---- Stage 2: the Python server (API + the built website) ------------------------
FROM python:3.12-slim
WORKDIR /app/backend
RUN pip install --no-cache-dir uv
COPY backend/pyproject.toml backend/uv.lock ./
# --locked: stop with a clear error if pyproject.toml and uv.lock disagree
RUN uv sync --locked --no-dev
COPY backend/ ./
COPY --from=frontend /app/frontend/dist /app/frontend/dist
ENV FRONTEND_DIST=/app/frontend/dist
# Railway sets PORT when the container starts (not at build time), hence the shell form.
CMD uv run --no-sync uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}
