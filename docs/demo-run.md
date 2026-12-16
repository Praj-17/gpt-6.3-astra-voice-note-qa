# Live demo results

These are the real results of `scripts/demo.py` calling GPT-6.3 Astra on December 16, 2026, run in a GitHub Actions job with the API key stored as a repository secret.

## Input

`samples/goa-trip-question.mp3`, a 9.6 second clip read out by ffmpeg's built-in flite text-to-speech voice. No human voice, on purpose.

## Output

```text
Transcript (English): Hi, quick voice note. I am planning a three-day trip to Goa in March. What are two things I should pack that people usually forget, and is March too hot for a beach trip?

Answer: Two often-forgotten essentials for Goa are a waterproof phone pouch and mosquito repellent for the evenings. March is hot, usually around 30–34°C during the day, but still great for a beach trip! Enjoy the beach in the mornings and late afternoons, avoid the midday sun, and stay hydrated.

Took 6.7 s

Follow-up answer:
- Pack a waterproof phone pouch for the beach.
- Bring mosquito repellent for the evenings.
- March is hot (30–34°C) but great for beaches. Avoid midday sun and stay hydrated.
```

## What it shows

1. **Transcript:** word for word, from a robotic voice, with the language detected as English.
2. **Answer:** both parts of the question answered in the same call that heard the audio.
3. **Follow-up:** "Give me that answer as three short bullet points." was sent with `previous_response_id` only, without uploading the audio again.

Run it yourself with `python scripts/demo.py` after setting `OPENAI_API_KEY`.
