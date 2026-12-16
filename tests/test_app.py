"""Offline tests: a fake OpenAI client stands in for the real API."""

import base64
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import astra
from app.main import app, get_client

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "goa-trip-question.mp3"


class FakeResponses:
    def __init__(self):
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        payload = {"transcript": "What should I pack?", "language": "English", "answer": "Sunscreen."}
        return SimpleNamespace(id=f"resp_{len(self.calls)}", model="gpt-6.3-astra", output_text=json.dumps(payload))


class FakeFiles:
    def __init__(self):
        self.uploads = []

    def create(self, file, purpose):
        self.uploads.append((file, purpose))
        return SimpleNamespace(id="file-123")


class FakeClient:
    def __init__(self):
        self.responses = FakeResponses()
        self.files = FakeFiles()


@pytest.fixture
def fake():
    client = FakeClient()
    app.dependency_overrides[get_client] = lambda: client
    yield client
    app.dependency_overrides.clear()


@pytest.mark.parametrize(
    "content_type,filename,expected",
    [
        ("audio/webm;codecs=opus", "x.webm", "audio/webm"),
        ("audio/x-wav", "x.wav", "audio/wav"),
        ("audio/mp3", None, "audio/mpeg"),
        ("audio/x-m4a", "note.m4a", "audio/mp4"),
        ("application/octet-stream", "note.ogg", "audio/ogg"),
        (None, "note.MP3", "audio/mpeg"),
        ("video/webm", "rec.webm", "audio/webm"),
    ],
)
def test_normalize_media_type(content_type, filename, expected):
    assert astra.normalize_media_type(content_type, filename) == expected


def test_normalize_rejects_unknown():
    with pytest.raises(astra.UnsupportedAudioError):
        astra.normalize_media_type("text/plain", "notes.txt")


def test_inline_audio_part_is_data_url():
    part = astra.inline_audio_part(b"abc", "audio/mpeg")
    assert part["type"] == "input_audio"
    assert part["audio_url"] == "data:audio/mpeg;base64," + base64.b64encode(b"abc").decode()


def test_ask_voice_note_builds_request():
    client = FakeClient()
    result = astra.ask_voice_note(client, b"fake-audio", "audio/webm", "Summarise it")
    call = client.responses.calls[0]
    assert call["model"] == astra.MODEL
    content = call["input"][0]["content"]
    assert content[0]["type"] == "input_audio"
    assert content[0]["audio_url"].startswith("data:audio/webm;base64,")
    assert "Summarise it" in content[1]["text"]
    assert call["text"]["format"]["type"] == "json_schema"
    assert result.answer == "Sunscreen."
    assert result.response_id == "resp_1"


def test_large_audio_goes_through_files_api(monkeypatch):
    monkeypatch.setattr(astra, "INLINE_LIMIT_BYTES", 4)
    client = FakeClient()
    astra.ask_voice_note(client, b"0123456789", "audio/mpeg")
    (filename, _, media_type), purpose = client.files.uploads[0]
    assert filename == "voice-note.mp3" and media_type == "audio/mpeg"
    assert purpose == "user_data"
    part = client.responses.calls[0]["input"][0]["content"][0]
    assert part == {"type": "input_audio", "file_id": "file-123"}


def test_optional_env_options(monkeypatch):
    monkeypatch.setenv("ASTRA_REASONING_EFFORT", "low")
    monkeypatch.setenv("ASTRA_SERVICE_TIER", "fast")
    client = FakeClient()
    astra.ask_voice_note(client, b"a", "audio/wav")
    call = client.responses.calls[0]
    assert call["reasoning"] == {"effort": "low"}
    assert call["service_tier"] == "fast"


def test_non_json_output_is_kept_as_answer():
    client = FakeClient()
    client.responses.create = lambda **kw: SimpleNamespace(id="r", model="m", output_text="plain text")
    result = astra.ask_voice_note(client, b"a", "audio/wav")
    assert result.answer == "plain text"


def test_empty_audio_rejected():
    with pytest.raises(ValueError):
        astra.ask_voice_note(FakeClient(), b"", "audio/wav")


def test_api_ask_with_sample(fake):
    http = TestClient(app)
    with SAMPLE.open("rb") as fh:
        res = http.post(
            "/api/ask",
            files={"audio": ("goa-trip-question.mp3", fh, "audio/mpeg")},
            data={"question": "Keep it short"},
        )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["answer"] == "Sunscreen."
    assert body["response_id"] == "resp_1"


def test_api_rejects_non_audio(fake):
    http = TestClient(app)
    res = http.post("/api/ask", files={"audio": ("notes.txt", b"hello", "text/plain")})
    assert res.status_code == 415


def test_api_follow_up_uses_previous_response(fake):
    http = TestClient(app)
    res = http.post("/api/follow-up", json={"previous_response_id": "resp_9", "question": "And in Hindi?"})
    assert res.status_code == 200
    call = fake.responses.calls[0]
    assert call["previous_response_id"] == "resp_9"
    assert call["input"][0]["content"][0]["text"] == "And in Hindi?"


def test_index_and_health():
    http = TestClient(app)
    assert http.get("/").status_code == 200
    assert http.get("/health").json()["model"] == astra.MODEL


def test_missing_key_gives_clear_error(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    http = TestClient(app)
    res = http.post("/api/ask", files={"audio": ("a.mp3", b"x", "audio/mpeg")})
    assert res.status_code == 500
    assert "OPENAI_API_KEY" in res.json()["detail"]
