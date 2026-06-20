import json
import os
import re
import threading

from . import article_fetcher, concept_extractor, news_hunter, ranker
from .models import Analysis, NewsList

CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cache")

_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock_for(key: str) -> threading.Lock:
    with _locks_guard:
        if key not in _locks:
            _locks[key] = threading.Lock()
        return _locks[key]


def _cache_path(name: str) -> str:
    os.makedirs(CACHE_DIR, exist_ok=True)
    safe = re.sub(r"[^a-zA-Z0-9_\-.]", "_", name)
    return os.path.join(CACHE_DIR, safe)


def _read(name: str):
    path = _cache_path(name)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return None


def _write(name: str, data) -> None:
    with open(_cache_path(name), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _validate_date(date_str: str) -> None:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_str):
        raise ValueError(f"Invalid date format: {date_str!r} (expected YYYY-MM-DD)")


def get_news(date_str: str, refresh: bool = False) -> NewsList:
    _validate_date(date_str)
    key = f"news_{date_str}.json"

    with _lock_for(key):
        if not refresh:
            cached = _read(key)
            if cached:
                news = NewsList.model_validate(cached)
                news.date = date_str
                return news

        articles = news_hunter.hunt(date_str)
        if not articles:
            news = NewsList(date=date_str, items=[])
            _write(key, news.model_dump())
            return news

        news = ranker.rank(articles)
        news.date = date_str
        _write(key, news.model_dump())
        return news


def get_analysis(date_str: str, item_id: str, refresh: bool = False) -> Analysis:
    _validate_date(date_str)
    key = f"analysis_{date_str}_{item_id}.json"

    with _lock_for(key):
        if not refresh:
            cached = _read(key)
            if cached:
                return Analysis.model_validate(cached)

        news = get_news(date_str)
        item = next((i for i in news.items if i.id == item_id), None)
        if item is None:
            raise KeyError(f"No story {item_id!r} for {date_str}")

        # Enrich with the full article body so the analyst has real material to
        # work with. Falls back to the RSS blurb if the fetch fails or is thin.
        full = article_fetcher.fetch_full_text(item.source_url) if item.source_url else ""
        article_text = full if len(full) > len(item.article_text) else item.article_text

        analysis = concept_extractor.analyze_and_extract(
            title=item.title,
            source_name=item.source_name,
            article_text=article_text,
        )
        _write(key, analysis.model_dump())
        return analysis


def concept_deep_dive(term: str, context: str = "") -> str:
    key = f"concept_{re.sub(r'[^a-z0-9]', '_', term.lower())[:50]}.json"

    with _lock_for(key):
        cached = _read(key)
        if cached:
            return cached["markdown"]

        markdown = concept_extractor.deep_dive(term, context)
        _write(key, {"term": term, "markdown": markdown})
        return markdown


def explain_term(term: str, context: str = "") -> str:
    # Cache by term so the same word explained repeatedly in a session costs
    # zero extra Groq calls (mirrors concept_deep_dive).
    key = f"explain_{re.sub(r'[^a-z0-9]', '_', term.lower())[:50]}.json"

    with _lock_for(key):
        cached = _read(key)
        if cached:
            return cached["markdown"]

        markdown = concept_extractor.explain_selection(term, context)
        _write(key, {"term": term, "markdown": markdown})
        return markdown
