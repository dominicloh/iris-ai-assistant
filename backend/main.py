"""HTTP endpoint connecting the Iris interface to the RAG pipeline."""

import os
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException
from openai import AuthenticationError, OpenAI, OpenAIError
from pydantic import BaseModel, Field

from auth import get_current_user
from rag import answer_question

# Prefer the key in this project's .env over an older key in the terminal.
load_dotenv(Path(__file__).with_name(".env"), override=True)
app = FastAPI(title="Iris practice API")


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    question: str
    history: list[ChatTurn] = Field(default_factory=list)


class ChatReply(BaseModel):
    answer: str
    sources: list[str]
    answer_type: str
    reply_style: str
    record_points: list[str]
    suggestions: list[str]
    follow_up_question: str


@app.post("/api/chat", response_model=ChatReply)
def chat(request: ChatRequest, user: dict = Depends(get_current_user)) -> ChatReply:
    if not request.question.strip():
        raise HTTPException(status_code=400, detail="Please enter a question.")

    if not os.getenv("OPENAI_API_KEY"):
        raise HTTPException(status_code=503, detail="Add OPENAI_API_KEY to backend/.env first.")

    try:
        # Keep the API key and all model calls on the Python side.
        history = [turn.model_dump() for turn in request.history[-16:]]
        result = answer_question(request.question, OpenAI(), history=history)
        return ChatReply(**result)
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=502,
            detail="The API key was rejected. Check backend/.env and restart the backend.",
        ) from exc
    except OpenAIError as exc:
        # Raw API errors can contain part of a key; never send them to the browser.
        raise HTTPException(status_code=502, detail="The OpenAI request failed. Check the backend terminal.") from exc
