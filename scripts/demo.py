"""Live demo: send a voice note to GPT-6.3 Astra and print what comes back.

Usage:
    OPENAI_API_KEY=... python scripts/demo.py [path/to/voice-note.mp3] ["typed question"]

With no arguments it uses samples/goa-trip-question.mp3. It also asks one
follow-up through previous_response_id, to show the audio stays in context.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import astra  # noqa: E402


def main() -> int:
    if not os.getenv("OPENAI_API_KEY"):
        print("OPENAI_API_KEY is not set. Add it as a repo secret or export it locally.")
        return 1

    from openai import OpenAI

    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "samples" / "goa-trip-question.mp3"
    question = sys.argv[2] if len(sys.argv) > 2 else None
    media_type = astra.normalize_media_type(None, path.name)
    client = OpenAI()

    print(f"Model: {astra.MODEL}")
    print(f"Voice note: {path.name} ({path.stat().st_size / 1024:.0f} KB, {media_type})\n")

    started = time.perf_counter()
    result = astra.ask_voice_note(client, path.read_bytes(), media_type, question)
    print(f"Transcript ({result.language}): {result.transcript}\n")
    print(f"Answer: {result.answer}\n")
    print(f"Took {time.perf_counter() - started:.1f} s · response id {result.response_id}\n")

    follow = astra.ask_follow_up(client, result.response_id, "Give me that answer as three short bullet points.")
    print(f"Follow-up answer:\n{follow.answer}")

    summary = os.getenv("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(f"## Voice note demo ({astra.MODEL})\n\n")
            fh.write(f"**Transcript:** {result.transcript}\n\n")
            fh.write(f"**Answer:** {result.answer}\n\n")
            fh.write(f"**Follow-up:**\n\n{follow.answer}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
