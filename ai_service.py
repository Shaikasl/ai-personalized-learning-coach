"""Gemini integration: API calls, retries, JSON parsing and validation helpers."""
from __future__ import annotations

import json
import os
import re
import time

import requests
from dotenv import load_dotenv

load_dotenv()

API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODEL = "gemini-2.5-flash"
SLEEP = time.sleep  # patched in tests


class AIServiceError(Exception):
    """Any problem talking to the LLM (shown to the user as a friendly message)."""


class AIResponseError(AIServiceError):
    """The LLM answered, but the answer was not valid for our schema."""


def get_api_key() -> str:
    load_dotenv(override=True)
    return os.getenv("GEMINI_API_KEY", "").strip()


def get_model() -> str:
    return os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL


def is_configured() -> bool:
    key = get_api_key()
    return bool(key) and key != "your_gemini_api_key_here"


def call_gemini(prompt: str, system: str | None = None, temperature: float = 0.6,
                max_retries: int = 3, timeout: int = 90) -> str:
    """Send one prompt to Gemini and return the raw text. Retries transient failures."""
    if not is_configured():
        raise AIServiceError("No Gemini API key found. Add GEMINI_API_KEY to your .env file and restart the app.")
    url = f"{API_BASE}/{get_model()}:generateContent"
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature, "maxOutputTokens": 16384,
                             "responseMimeType": "application/json"},
    }
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    headers = {"x-goog-api-key": get_api_key(), "Content-Type": "application/json"}

    last = "unknown problem"
    for attempt in range(max_retries):
        try:
            resp = requests.post(url, json=body, headers=headers, timeout=timeout)
        except requests.RequestException as exc:
            last = f"network problem ({type(exc).__name__})"
        else:
            if resp.status_code == 200:
                return _extract_text(resp)
            if resp.status_code in (400, 401, 403, 404):
                raise AIServiceError("Gemini rejected the request. Please check GEMINI_API_KEY and GEMINI_MODEL in your .env file.")
            last = "rate limit reached" if resp.status_code == 429 else f"server error {resp.status_code}"
        if attempt < max_retries - 1:
            SLEEP(min(2 ** attempt, 8))
    raise AIServiceError(f"Could not get a response from Gemini after {max_retries} attempts ({last}). Please try again in a moment.")


def _extract_text(resp) -> str:
    try:
        data = resp.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise AIResponseError("Gemini returned an empty or blocked response. Please try again.") from exc


def parse_json(raw: str):
    """Parse JSON from model text, tolerating ```json fences and stray prose."""
    text = (raw or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start:end + 1])
        raise


def generate_validated(prompt: str, validator, system: str | None = None, attempts: int = 3,
                       temperature: float = 0.6):
    """Call Gemini, parse JSON and run `validator` (raises ValueError when invalid).
    On invalid output, tell the model what was wrong and retry."""
    feedback, last_error = "", None
    for _ in range(attempts):
        raw = call_gemini(prompt + feedback, system=system, temperature=temperature)
        try:
            return validator(parse_json(raw))
        except ValueError as exc:  # includes JSONDecodeError
            last_error = exc
            feedback = f"\n\nYour previous reply was rejected: {exc}. Reply again with ONLY valid JSON that follows the schema exactly."
    raise AIResponseError(f"The AI returned an invalid answer {attempts} times ({last_error}). Please try again.")


def as_text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def as_text_list(value) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    return [v.strip() for v in value if isinstance(v, str) and v.strip()]
