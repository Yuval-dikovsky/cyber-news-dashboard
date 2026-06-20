import json
import os
import re
import time

from groq import Groq, RateLimitError
from dotenv import load_dotenv

load_dotenv()

_key = os.getenv("GROQ_API_KEY", "")
if not _key:
    raise RuntimeError(
        "GROQ_API_KEY is not set. Add your key to .env "
        "(get one free at https://console.groq.com)"
    )

_client = Groq(api_key=_key)

# llama-3.3-70b-versatile: 14,400 RPD / 30 RPM / ~6,000 TPM on free tier
_MODEL = "llama-3.3-70b-versatile"

# 2s gap keeps TPM comfortable at normal interactive usage
_CALL_GAP_SECONDS = 2


def _call_with_backoff(fn, retries: int = 3):
    for attempt in range(retries):
        time.sleep(_CALL_GAP_SECONDS)
        try:
            return fn()
        except RateLimitError as exc:
            if attempt == retries - 1:
                raise RuntimeError(
                    f"Groq rate-limit persists after {retries} retries. "
                    "Wait a minute and try again."
                ) from exc
            wait = getattr(exc, "retry_after", None) or 30
            time.sleep(float(wait))
        except Exception:
            raise


def run_text(system: str, user: str, max_tokens: int = 350) -> str:
    def _call():
        resp = _client.chat.completions.create(
            model=_MODEL,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_tokens=max_tokens,
        )
        return resp.choices[0].message.content

    return _call_with_backoff(_call)


def _repair_json(raw: str) -> str:
    """Drop any backslash that isn't part of a valid JSON escape sequence.
    llama-3.3 occasionally emits invalid escapes (e.g. \\' inside a string),
    which makes Groq's strict JSON validator 400 even though the content is fine.
    """
    return re.sub(r'\\(?![\\/"bfnrtu])', "", raw)


def _salvage_json(exc: Exception):
    """Recover the model's output from a Groq json_validate_failed (400) error.
    The full generation is returned in the error body under 'failed_generation'.
    Returns a parsed dict, or None if nothing usable can be recovered.
    """
    body = getattr(exc, "body", None)
    if isinstance(body, str):
        try:
            body = json.loads(body)
        except Exception:
            body = None
    gen = None
    if isinstance(body, dict):
        gen = (body.get("error") or {}).get("failed_generation")
    if not gen:
        return None
    for candidate in (gen, gen.replace("\\'", "'"), _repair_json(gen)):
        try:
            return json.loads(candidate)
        except Exception:
            continue
    return None


def run_json(system: str, user: str, max_tokens: int = 550) -> dict:
    def _call():
        resp = _client.chat.completions.create(
            model=_MODEL,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            response_format={"type": "json_object"},
            max_tokens=max_tokens,
        )
        return json.loads(resp.choices[0].message.content)

    try:
        return _call_with_backoff(_call)
    except Exception as exc:
        salvaged = _salvage_json(exc)
        if salvaged is not None:
            return salvaged
        raise
