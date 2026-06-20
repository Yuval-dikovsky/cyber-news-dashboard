"""Fetch the full body of an article so the analyst has real material to work with.

The RSS feeds only give a ~500-char blurb. This module downloads the actual page
and extracts the main text plus any code blocks, so Groq can reproduce real
commands, IOCs, and detection rules. Best-effort: any failure returns "" and the
caller falls back to the RSS description.
"""
from __future__ import annotations

import re
import urllib.request

try:
    from bs4 import BeautifulSoup
except Exception:  # bs4 not installed — degrade gracefully
    BeautifulSoup = None  # type: ignore

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

# Tags that never contain article body — strip them before extraction.
_DROP = ["script", "style", "nav", "header", "footer", "aside", "form", "noscript"]

_MAX_CHARS = 8000


def _clean(text: str) -> str:
    return re.sub(r"[ \t]+", " ", text).strip()


def fetch_full_text(url: str, timeout: int = 8) -> str:
    """Return the main article text (+ fenced code blocks), or "" on any failure."""
    if not url or BeautifulSoup is None:
        return ""

    try:
        req = urllib.request.Request(url, headers={"User-Agent": _UA})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ctype = resp.headers.get("Content-Type", "")
            if "html" not in ctype.lower():
                return ""
            raw = resp.read(2_000_000)  # cap download at ~2 MB
    except Exception:
        return ""

    try:
        soup = BeautifulSoup(raw, "html.parser")
    except Exception:
        return ""

    for tag in soup(_DROP):
        tag.decompose()

    # Pull out code blocks first so they survive as fenced markdown.
    code_blocks: list[str] = []
    for pre in soup.find_all("pre"):
        code = pre.get_text("\n").strip()
        if code:
            code_blocks.append(f"```\n{code}\n```")

    # Find the main content container: prefer <article>, else the node with the
    # most paragraph text.
    container = soup.find("article")
    if container is None:
        best, best_len = None, 0
        for cand in soup.find_all(["main", "div", "section"]):
            plen = sum(len(p.get_text()) for p in cand.find_all("p", recursive=False))
            if plen > best_len:
                best, best_len = cand, plen
        container = best or soup.body or soup

    paragraphs = [
        _clean(p.get_text(" "))
        for p in container.find_all(["p", "li", "h2", "h3"])
    ]
    body = "\n\n".join(p for p in paragraphs if len(p) > 1)

    parts = [body]
    if code_blocks:
        parts.append("\n\n### Code / commands from the article\n")
        parts.append("\n\n".join(code_blocks))
    full = "\n".join(parts).strip()

    if len(full) < 400:  # extraction too thin to be useful
        return ""

    return full[:_MAX_CHARS]
