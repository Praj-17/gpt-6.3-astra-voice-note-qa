# Voice Note Q&A with GPT-6.3 Astra, FastAPI and the OpenAI Responses API

[![CI](https://github.com/Praj-17/gpt-6.3-astra-voice-note-qa/actions/workflows/ci.yml/badge.svg)](https://github.com/Praj-17/gpt-6.3-astra-voice-note-qa/actions/workflows/ci.yml)

Record a voice note in your browser (or upload one), and GPT-6.3 Astra listens to it and answers. No Whisper step, no separate transcription service. The audio goes straight into one Responses API call, and you get back what was said and the reply in a single JSON object.

You can then ask typed follow-ups about the same note. The app passes `previous_response_id`, so the audio stays in context and is not uploaded again.

**Blog post:** [I Built a Voice Note Q&A App with GPT-6.3 Astra, FastAPI and the OpenAI Responses API](https://medium.com/towards-artificial-intelligence/i-built-a-voice-note-q-a-app-with-gpt-6-3-astra-fastapi-and-the-openai-responses-api-e9a81fad52c0) on Towards AI

![Architecture: browser to FastAPI to the Responses API](docs/architecture.svg)

<!-- Screenshot placeholder: add docs/screenshot.png of the app after a real run -->

## What it does

- Record a voice note with the mic, or upload a `.wav`, `.mp3`, `.m4a`, `.webm` or `.ogg` file.
- Add an optional typed question, like "Summarise this in two lines".
- Get the transcript, the language spoken and the answer, from one model call.
- Ask follow-up questions about the same note.

## How it works

GPT-6.3 Astra is the model in the Responses API that understands audio directly. You send the recording as an `input_audio` content part, next to an `input_text` part:

```python
response = client.responses.create(
    model="gpt-6.3-astra",
    instructions=SYSTEM_PROMPT,
    input=[{
        "role": "user",
        "content": [
            {"type": "input_audio", "audio_url": "data:audio/webm;base64,...."},
            {"type": "input_text", "text": "Here is my voice note."},
        ],
    }],
    text={"format": RESPONSE_SCHEMA},  # strict JSON: transcript, language, answer
)
```

A few details that matter in practice:

1. **Browser formats.** Chrome and Firefox record `audio/webm;codecs=opus`, Safari records `audio/mp4`. The API wants the plain media type, so `app/astra.py` strips codec parameters and maps aliases like `audio/x-wav` and `audio/x-m4a`.
2. **Small files go inline, big files go through the Files API.** A base64 data URL can be up to 50 MiB, so anything above about 36 MiB of raw audio is uploaded with `purpose="user_data"` and referenced by `file_id` (up to 100 MiB). Each clip can be up to 20 minutes.
3. **Structured output.** A strict JSON schema means the page always gets `transcript`, `language` and `answer` as separate fields, instead of parsing free text.
4. **Follow-ups.** `/api/follow-up` sends only the new text plus `previous_response_id`. The earlier audio still counts toward the 64 MiB per-request audio limit, so start a fresh note for long sessions.

Optional knobs, set as environment variables:

| Variable | What it does |
|---|---|
| `ASTRA_MODEL` | Model id, defaults to `gpt-6.3-astra` |
| `ASTRA_REASONING_EFFORT` | Sends `reasoning.effort`, for example `low` for snappier replies |
| `ASTRA_SERVICE_TIER` | Sends `service_tier`, for example `fast` for Fast mode |

## Project layout

```
app/
  astra.py        # Responses API call, audio handling, JSON parsing
  main.py         # FastAPI routes: /, /health, /api/ask, /api/follow-up
  static/         # record/upload page (plain HTML, CSS, JS)
scripts/demo.py   # live demo from the command line, also used by CI
samples/          # a short sample voice note
tests/            # offline tests with a fake OpenAI client
```

## Live demo results

A real run on the sample voice note transcribed it word for word and answered in 6.7 seconds. The full output, including a follow-up, is in [docs/demo-run.md](docs/demo-run.md).

## Run it locally

You need Python 3.10 or newer and an OpenAI API key.

```bash
git clone https://github.com/Praj-17/gpt-6.3-astra-voice-note-qa.git
cd gpt-6.3-astra-voice-note-qa
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export OPENAI_API_KEY=sk-...
uvicorn app.main:app --reload
```

Open http://localhost:8000, press Record, say something, press Stop, then Ask Astra. Browsers only allow the mic on `localhost` or `https`.

Try it from the terminal with the sample voice note:

```bash
python scripts/demo.py
python scripts/demo.py path/to/your-note.m4a "What's the main point?"
```

The API docs are at http://localhost:8000/docs.

## Tests

The tests never call OpenAI. A fake client checks the request shape, the media type handling, the Files API fallback and the endpoints.

```bash
pip install -r requirements-dev.txt
pytest -q
```

## GitHub Action

`.github/workflows/ci.yml` runs two jobs on every push to `main` and on demand:

1. **Unit tests**, which need no key.
2. **Live demo**, which sends `samples/goa-trip-question.mp3` to GPT-6.3 Astra and writes the transcript and answer to the run summary. It uses the `OPENAI_API_KEY` repository secret and skips itself with a notice when the secret is not set.

To add the secret: repo **Settings**, then **Secrets and variables**, then **Actions**, then **New repository secret**, name it `OPENAI_API_KEY` and paste your key. Then open **Actions**, pick **CI** and press **Run workflow**.

## Cost

GPT-6.3 Astra is priced per million tokens ($8 input, $40 output at launch, per OpenAI's announcement). A short voice note and reply is a small request, but keep an eye on usage if you leave the demo running on every push.

## Questions

Want to talk through this project? Book a slot on [Topmate](https://topmate.io/prajwal_waykos).

## License

MIT
