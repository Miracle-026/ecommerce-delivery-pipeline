"""The one place that talks to an LLM provider. Another provider needs one more function here."""

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from dotenv import load_dotenv

MODEL = "gemini-3.5-flash-lite"
# US dollars per million tokens on the paid tier, looked up on 29 December 2026. The free tier
# costs nothing. Check https://ai.google.dev/gemini-api/docs/pricing before quoting a cost.
INPUT_PRICE, OUTPUT_PRICE = 0.30, 2.50
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
WAITS = (15, 30, 60)  # seconds between tries, long enough for a limit per minute to pass


class LimitReached(Exception):
    """The provider is refusing more requests for now, or is not answering."""


@dataclass(frozen=True)
class Reply:
    text: str
    input_tokens: int
    output_tokens: int  # includes any "thinking", which is billed as output


def api_key() -> str:
    load_dotenv()
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise SystemExit("GEMINI_API_KEY is not set. Add it to .env, see .env.example.")
    return key


def ask_gemini(instructions: str, message: str, schema: dict) -> Reply:
    """Send one request. The schema makes the answer JSON of a fixed shape."""
    body = {
        "systemInstruction": {"parts": [{"text": instructions}]},
        "contents": [{"role": "user", "parts": [{"text": message}]}],
        "generationConfig": {
            "responseFormat": {"text": {"mimeType": "APPLICATION_JSON", "schema": schema}},
        },
    }
    request = urllib.request.Request(
        URL.format(model=MODEL),
        data=json.dumps(body).encode(),
        # In a header, not in the address, so the key never appears in a log or an error.
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key()},
    )
    answer = _send(request)
    usage = answer.get("usageMetadata", {})
    try:
        parts = answer["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError):
        parts = []  # blocked or empty: the caller sees text it cannot use and asks again
    return Reply(
        text="".join(part.get("text", "") for part in parts if not part.get("thought")),
        input_tokens=usage.get("promptTokenCount", 0),
        output_tokens=usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0),
    )


def _send(request: urllib.request.Request) -> dict:
    """Try again when the provider is busy. Stop at once when the request itself is wrong."""
    for wait in (*WAITS, None):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            detail = error.read().decode(errors="replace")[:500]
            if error.code != 429 and error.code < 500:
                raise SystemExit(f"Gemini refused the request ({error.code}): {detail}") from None
            reason = f"{error.code}: {detail}"
        except (urllib.error.URLError, TimeoutError) as error:
            reason = str(error)
        if wait is None:
            raise LimitReached(reason)
        time.sleep(wait)
    raise AssertionError("unreachable")
