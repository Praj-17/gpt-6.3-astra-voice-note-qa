"""Talk to GPT-6.3 Astra about a voice note through the OpenAI Responses API.

GPT-6.3 Astra understands audio directly, so there is no separate
speech-to-text step. We send the recording as an `input_audio` content part
next to an `input_text` instruction, and ask for a small JSON object back
with the transcript and the answer.
"""

from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass
from typing import Any, Optional

MODEL = os.getenv("ASTRA_MODEL", "gpt-6.3-astra")

# Inline data URLs may be up to 50 MiB including base64 overhead (4/3).
# Anything bigger goes through the Files API (up to 100 MiB).
INLINE_LIMIT_BYTES = 36 * 1024 * 1024
MAX_UPLOAD_BYTES = 100 * 1024 * 1024

# Container formats the Responses API accepts, keyed by media type.
SUPPORTED_TYPES = {
    "audio/wav": ".wav",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
    "audio/webm": ".webm",
    "audio/ogg": ".ogg",
}

# Browsers and OSes report the same formats under several names.
_ALIASES = {
    "audio/x-wav": "audio/wav",
    "audio/wave": "audio/wav",
    "audio/vnd.wave": "audio/wav",
    "audio/mp3": "audio/mpeg",
    "audio/x-m4a": "audio/mp4",
    "audio/m4a": "audio/mp4",
    "audio/aac": "audio/mp4",
    "video/webm": "audio/webm",  # Chrome sometimes labels audio-only webm as video
    "video/mp4": "audio/mp4",
    "application/ogg": "audio/ogg",
}

_EXTENSIONS = {ext: mime for mime, ext in SUPPORTED_TYPES.items()}
_EXTENSIONS[".mpeg"] = "audio/mpeg"
_EXTENSIONS[".oga"] = "audio/ogg"
_EXTENSIONS[".opus"] = "audio/ogg"

SYSTEM_PROMPT = (
    "You answer voice notes. Listen to the audio carefully. "
    "First write down what the speaker said, word for word, as the transcript. "
    "Then answer what they asked, in plain friendly language, in the language "
    "they spoke. If the note has no clear question, reply helpfully to what they "
    "said. If the user also typed a question, answer that about the audio. "
    "Keep the answer short unless they asked for detail."
)

RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "json_schema",
    "name": "voice_note_answer",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "transcript": {"type": "string", "description": "What the speaker said."},
            "language": {"type": "string", "description": "Language the speaker used."},
            "answer": {"type": "string", "description": "The reply to the voice note."},
        },
        "required": ["transcript", "language", "answer"],
        "additionalProperties": False,
    },
}


class UnsupportedAudioError(ValueError):
    """Raised when the upload is not an audio format Astra accepts."""


@dataclass
class VoiceAnswer:
    transcript: str
    language: str
    answer: str
    response_id: str
    model: str

    def to_dict(self) -> dict[str, str]:
        return {
            "transcript": self.transcript,
            "language": self.language,
            "answer": self.answer,
            "response_id": self.response_id,
            "model": self.model,
        }


def normalize_media_type(content_type: Optional[str], filename: Optional[str] = None) -> str:
    """Map a browser content type or filename to a media type the API accepts.

    `audio/webm;codecs=opus` becomes `audio/webm`, `audio/x-wav` becomes
    `audio/wav`, and a missing or generic type falls back to the file extension.
    """
    mime = (content_type or "").split(";")[0].strip().lower()
    mime = _ALIASES.get(mime, mime)
    if mime in SUPPORTED_TYPES:
        return mime
    if filename and "." in filename:
        ext = "." + filename.rsplit(".", 1)[1].lower()
        if ext in _EXTENSIONS:
            return _EXTENSIONS[ext]
    raise UnsupportedAudioError(
        f"Unsupported audio type {content_type!r}. Use wav, mp3, m4a, webm or ogg."
    )


def inline_audio_part(audio: bytes, media_type: str) -> dict[str, Any]:
    """Build an `input_audio` content part that carries the audio as a data URL."""
    encoded = base64.b64encode(audio).decode("ascii")
    return {"type": "input_audio", "audio_url": f"data:{media_type};base64,{encoded}"}


def file_audio_part(client: Any, audio: bytes, media_type: str) -> dict[str, Any]:
    """Upload large audio through the Files API and reference it by id."""
    filename = "voice-note" + SUPPORTED_TYPES[media_type]
    uploaded = client.files.create(file=(filename, audio, media_type), purpose="user_data")
    return {"type": "input_audio", "file_id": uploaded.id}


def build_input(audio_part: dict[str, Any], question: Optional[str]) -> list[dict[str, Any]]:
    text = "Here is my voice note."
    if question and question.strip():
        text += f" My typed question about it: {question.strip()}"
    return [
        {
            "role": "user",
            "content": [audio_part, {"type": "input_text", "text": text}],
        }
    ]


def build_follow_up_input(question: str) -> list[dict[str, Any]]:
    return [{"role": "user", "content": [{"type": "input_text", "text": question.strip()}]}]


def _request_options() -> dict[str, Any]:
    """Optional knobs from the environment, sent only when set."""
    options: dict[str, Any] = {}
    effort = os.getenv("ASTRA_REASONING_EFFORT")
    if effort:
        options["reasoning"] = {"effort": effort}
    tier = os.getenv("ASTRA_SERVICE_TIER")  # e.g. "fast" for Fast mode
    if tier:
        options["service_tier"] = tier
    return options


def _parse(response: Any) -> VoiceAnswer:
    raw = getattr(response, "output_text", "") or ""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        # Should not happen with a strict schema, but never lose the answer.
        data = {"transcript": "", "language": "", "answer": raw}
    return VoiceAnswer(
        transcript=str(data.get("transcript", "")),
        language=str(data.get("language", "")),
        answer=str(data.get("answer", "")),
        response_id=getattr(response, "id", ""),
        model=getattr(response, "model", MODEL),
    )


def ask_voice_note(
    client: Any,
    audio: bytes,
    media_type: str,
    question: Optional[str] = None,
) -> VoiceAnswer:
    """Send one voice note to GPT-6.3 Astra and return transcript and answer."""
    if not audio:
        raise ValueError("The voice note is empty.")
    if len(audio) > MAX_UPLOAD_BYTES:
        raise ValueError("The voice note is larger than 100 MiB.")

    if len(audio) <= INLINE_LIMIT_BYTES:
        part = inline_audio_part(audio, media_type)
    else:
        part = file_audio_part(client, audio, media_type)

    response = client.responses.create(
        model=MODEL,
        instructions=SYSTEM_PROMPT,
        input=build_input(part, question),
        text={"format": RESPONSE_SCHEMA},
        **_request_options(),
    )
    return _parse(response)


def ask_follow_up(client: Any, previous_response_id: str, question: str) -> VoiceAnswer:
    """Ask a typed follow-up about the same voice note.

    `previous_response_id` keeps the audio in context, so we don't resend it.
    """
    if not question or not question.strip():
        raise ValueError("The follow-up question is empty.")
    response = client.responses.create(
        model=MODEL,
        instructions=SYSTEM_PROMPT,
        previous_response_id=previous_response_id,
        input=build_follow_up_input(question),
        text={"format": RESPONSE_SCHEMA},
        **_request_options(),
    )
    return _parse(response)
