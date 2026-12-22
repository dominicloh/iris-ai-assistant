"""HTTP endpoints connecting the Iris interface to the RAG pipeline and the conversation store."""

import logging
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4

from dotenv import load_dotenv
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException
from openai import AuthenticationError, OpenAI, OpenAIError
from pydantic import BaseModel, Field, StringConstraints

import db
import images
import kb
from auth import get_current_user
from rag import answer_question, load_records, record_vectors
from spa import mount_frontend
from titles import fallback_title, make_title

# Prefer the key in this project's .env over an older key in the terminal.
load_dotenv(Path(__file__).with_name(".env"), override=True)
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load the knowledge base and build its search index once at startup, so the first question is fast.
    try:
        if os.getenv("OPENAI_API_KEY"):
            record_vectors(load_records(), OpenAI())
    except Exception as exc:  # the server still starts; questions will report the problem
        log.warning("knowledge base warm-up failed: %s: %s", type(exc).__name__, exc)
    yield


app = FastAPI(title="Iris practice API", lifespan=lifespan)
log = logging.getLogger("iris")
title_pool = ThreadPoolExecutor(max_workers=4)  # lets the title be written while the answer is being written


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    question: str
    history: list[ChatTurn] = Field(default_factory=list)
    conversation_id: UUID | None = None  # None = start a new saved conversation


class RenameRequest(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class ChatReply(BaseModel):
    answer: str
    sources: list[str]
    answer_type: str
    reply_style: str
    record_points: list[str]
    suggestions: list[str]
    follow_up_question: str
    images: list[dict] = Field(default_factory=list)  # each: file, caption, url
    conversation_id: str | None = None
    title: str | None = None  # set for a new conversation


def store_unavailable() -> HTTPException:
    return HTTPException(status_code=502, detail="Could not reach the conversation store. Try again shortly.")


@app.post("/api/chat", response_model=ChatReply)
def chat(request: ChatRequest, background_tasks: BackgroundTasks, user: dict = Depends(get_current_user)) -> ChatReply:
    if not request.question.strip():
        raise HTTPException(status_code=400, detail="Please enter a question.")

    if not os.getenv("OPENAI_API_KEY"):
        raise HTTPException(status_code=503, detail="Add OPENAI_API_KEY to backend/.env first.")

    token = user["token"]

    # Check the conversation is really yours BEFORE spending money on OpenAI.
    if request.conversation_id is not None:
        try:
            if db.get_conversation(token, str(request.conversation_id)) is None:
                raise HTTPException(status_code=404, detail="Conversation not found.")
        except db.DbError as exc:
            log.warning("conversation lookup failed: %s", exc)
            raise store_unavailable() from exc

    try:
        # Keep the API key and all model calls on the Python side.
        history = [turn.model_dump() for turn in request.history[-16:]]
        client = OpenAI()
        is_new = request.conversation_id is None
        # For a new chat, write its title at the same time as the answer, so it adds no waiting.
        title_job = title_pool.submit(make_title, client, request.question) if is_new else None
        result = answer_question(request.question, client, history=history)
        result.setdefault("images", [])  # picture names for the cited records (chosen in rag.py)
        log.warning("answer used records %s; pictures %s", result.get("sources"), [i["file"] for i in result["images"]])
        result.setdefault("images", [])  # picture names for the cited records (chosen in rag.py)
    except kb.KbError as exc:
        log.warning("knowledge base unavailable: %s", exc)
        raise HTTPException(status_code=503, detail="The knowledge base is unavailable. Try again shortly.") from exc
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=502,
            detail="The API key was rejected. Check backend/.env and restart the backend.",
        ) from exc
    except OpenAIError as exc:
        # Raw API errors can contain part of a key; never send them to the browser.
        raise HTTPException(status_code=502, detail="The OpenAI request failed. Check the backend terminal.") from exc

    # Reply immediately; the database writes happen AFTER the response is sent.
    # A new chat gets its ID here (not from the database) so the browser can have it right away.
    conversation_id = str(request.conversation_id) if request.conversation_id else str(uuid4())
    title = None
    if is_new:
        try:
            title = title_job.result(timeout=5)
        except Exception:
            title = fallback_title(request.question)
    background_tasks.add_task(save_exchange, token, conversation_id, title,
                              request.question.strip(), result)
    # Short-lived links, made fresh for this reply. Only the file names are saved with the chat.
    reply = {**result, "images": images.sign(result["images"])}
    return ChatReply(**reply, conversation_id=conversation_id, title=title)


def save_exchange(token: str, conversation_id: str, new_title: str | None, question: str, result: dict) -> None:
    """Best-effort: if the database hiccups the user already has their answer; we only log it."""
    try:
        if new_title is not None:  # only set for a brand-new conversation
            db.create_conversation(token, new_title, conversation_id)
        meta = {key: result[key] for key in
                ("sources", "answer_type", "reply_style", "record_points", "suggestions", "follow_up_question", "images")}
        db.save_exchange(token, conversation_id, question, result["answer"], meta)
    except db.DbError as exc:
        log.warning("could not save conversation: %s", exc)


@app.get("/api/conversations")
def list_conversations(user: dict = Depends(get_current_user)) -> list[dict]:
    try:
        return db.list_conversations(user["token"])
    except db.DbError as exc:
        log.warning("list failed: %s", exc)
        raise store_unavailable() from exc


@app.get("/api/conversations/{conversation_id}")
def get_conversation(conversation_id: UUID, user: dict = Depends(get_current_user)) -> dict:
    try:
        conversation = db.get_conversation(user["token"], str(conversation_id))
        if conversation is None:
            raise HTTPException(status_code=404, detail="Conversation not found.")
        messages = db.list_messages(user["token"], str(conversation_id))
        return {**conversation, "messages": images.link_messages(messages)}
    except db.DbError as exc:
        log.warning("load failed: %s", exc)
        raise store_unavailable() from exc


@app.patch("/api/conversations/{conversation_id}")
def rename_conversation(conversation_id: UUID, body: RenameRequest, user: dict = Depends(get_current_user)) -> dict:
    try:
        renamed = db.rename_conversation(user["token"], str(conversation_id), body.title)
    except db.DbError as exc:
        log.warning("rename failed: %s", exc)
        raise store_unavailable() from exc
    if renamed is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return renamed


@app.delete("/api/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: UUID, user: dict = Depends(get_current_user)) -> None:
    try:
        db.delete_conversation(user["token"], str(conversation_id))
    except db.DbError as exc:
        log.warning("delete failed: %s", exc)
        raise store_unavailable() from exc


@app.get("/api/health")
def health() -> dict:
    """For the hosting platform's health check. No sign-in, and it reveals nothing."""
    return {"status": "ok"}


# MUST stay last: serves the built React app for every address that is not an /api route.
mount_frontend(app, Path(os.getenv("FRONTEND_DIST", Path(__file__).parent.parent / "frontend" / "dist")))