"""FastAPI app: record or upload a voice note, get an answer from GPT-6.3 Astra."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import astra

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(
    title="Voice Note Q&A with GPT-6.3 Astra",
    description="Send a voice note, get a transcript and an answer in one Responses API call.",
    version="1.0.0",
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@lru_cache
def _client() -> Any:
    from openai import OpenAI

    return OpenAI()  # reads OPENAI_API_KEY from the environment


def get_client() -> Any:
    """FastAPI dependency, swapped for a fake in tests."""
    if not os.getenv("OPENAI_API_KEY"):
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY is not set on the server.")
    return _client()


class FollowUp(BaseModel):
    previous_response_id: str
    question: str


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "model": astra.MODEL}


@app.post("/api/ask")
async def ask(
    audio: UploadFile = File(..., description="Voice note: wav, mp3, m4a, webm or ogg"),
    question: Optional[str] = Form(None, description="Optional typed question about the note"),
    client: Any = Depends(get_client),
) -> dict[str, str]:
    try:
        media_type = astra.normalize_media_type(audio.content_type, audio.filename)
    except astra.UnsupportedAudioError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc

    data = await audio.read()
    try:
        result = astra.ask_voice_note(client, data, media_type, question)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # surface API errors without a stack trace
        raise HTTPException(status_code=502, detail=f"OpenAI request failed: {exc}") from exc
    return result.to_dict()


@app.post("/api/follow-up")
def follow_up(body: FollowUp, client: Any = Depends(get_client)) -> dict[str, str]:
    try:
        result = astra.ask_follow_up(client, body.previous_response_id, body.question)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"OpenAI request failed: {exc}") from exc
    return result.to_dict()
