"""Shared Anthropic client and call helpers used by every agent in the pipeline."""

import os

import anthropic
from dotenv import load_dotenv

load_dotenv()

MODEL = "claude-opus-4-8"

# Server-side web search — runs on Anthropic infrastructure, no client execution needed.
WEB_SEARCH_TOOL = {"type": "web_search_20260209", "name": "web_search", "max_uses": 8}

_client = None


def get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise RuntimeError(
                "ANTHROPIC_API_KEY is not set. Copy .env.example to .env and add your key."
            )
        _client = anthropic.Anthropic()
    return _client


def run_research(system: str, prompt: str, max_continuations: int = 5) -> str:
    """Run a web-search-enabled research call and return the consolidated text.

    Server-side tools use an internal sampling loop; when it hits the iteration
    limit the API returns stop_reason == "pause_turn" and we re-send to resume.
    """
    client = get_client()
    messages = [{"role": "user", "content": prompt}]

    response = client.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=system,
        thinking={"type": "adaptive"},
        tools=[WEB_SEARCH_TOOL],
        messages=messages,
    )

    continuations = 0
    while response.stop_reason == "pause_turn" and continuations < max_continuations:
        messages = [
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": response.content},
        ]
        response = client.messages.create(
            model=MODEL,
            max_tokens=16000,
            system=system,
            thinking={"type": "adaptive"},
            tools=[WEB_SEARCH_TOOL],
            messages=messages,
        )
        continuations += 1

    return "".join(block.text for block in response.content if block.type == "text")


def run_structured(prompt: str, output_model):
    """Run a no-tools structuring call that returns a validated Pydantic instance.

    Kept separate from research calls because structured outputs are incompatible
    with web-search citations — research produces text, this call shapes it.
    """
    client = get_client()
    response = client.messages.parse(
        model=MODEL,
        max_tokens=16000,
        messages=[{"role": "user", "content": prompt}],
        output_format=output_model,
    )
    return response.parsed_output


def run_text(system: str, prompt: str, max_tokens: int = 4000) -> str:
    """Plain text completion with adaptive thinking (no tools)."""
    client = get_client()
    response = client.messages.create(
        model=MODEL,
        max_tokens=max_tokens,
        system=system,
        thinking={"type": "adaptive"},
        messages=[{"role": "user", "content": prompt}],
    )
    return "".join(block.text for block in response.content if block.type == "text")
