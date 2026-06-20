from __future__ import annotations

import html
import re
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

# Curated, high-signal cybersecurity sources.
# Daily-news feeds fill most dates; the research blogs post less often but carry
# deep technical write-ups (commands, IOCs, detection rules) when they do.
FEEDS = [
    # Daily news
    ("Bleeping Computer", "https://www.bleepingcomputer.com/feed/"),
    ("The Hacker News",   "https://feeds.feedburner.com/TheHackersNews"),
    ("Krebs on Security", "https://krebsonsecurity.com/feed/"),
    ("ESET WeLiveSecurity", "https://www.welivesecurity.com/en/feed/"),
    # Deep-dive research blogs
    ("The DFIR Report",   "https://thedfirreport.com/feed/"),
    ("Huntress",          "https://www.huntress.com/blog/rss.xml"),
    ("Check Point Research", "https://research.checkpoint.com/feed/"),
    ("CrowdStrike",       "https://www.crowdstrike.com/blog/feed/"),
    ("Akamai Security Research", "https://feeds.feedburner.com/akamai/blog"),
    ("Malwarebytes",      "https://www.malwarebytes.com/blog/feed/index.xml"),
]

_ATOM = "http://www.w3.org/2005/Atom"
_DC   = "http://purl.org/dc/elements/1.1/"


@dataclass
class RSSArticle:
    title: str
    description: str
    link: str
    source_name: str
    pub_date: datetime


def _strip(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _parse_date(raw: str | None) -> datetime | None:
    if not raw:
        return None
    raw = raw.strip()
    try:
        return parsedate_to_datetime(raw).astimezone(timezone.utc)
    except Exception:
        pass
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(raw, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except ValueError:
            continue
    return None


def _fetch(source_name: str, url: str, timeout: int = 12) -> list[RSSArticle]:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "CyberIntel/2.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)
    except Exception:
        return []

    items = root.findall(".//item") or root.findall(f".//{{{_ATOM}}}entry")
    out: list[RSSArticle] = []

    for item in items:
        def _text(tags: list[str]) -> str:
            for tag in tags:
                el = item.find(tag)
                if el is not None and el.text:
                    return el.text
            return ""

        title = _strip(_text(["title", f"{{{_ATOM}}}title"]))
        if not title:
            continue

        desc = _strip(_text([
            "description", f"{{{_ATOM}}}summary", f"{{{_ATOM}}}content",
        ]))

        link_el = item.find("link")
        if link_el is not None:
            link = (link_el.text or "").strip()
        else:
            link_el = item.find(f"{{{_ATOM}}}link")
            link = (link_el.get("href") or "") if link_el is not None else ""

        date_raw = _text([
            "pubDate", "pubdate",
            f"{{{_ATOM}}}published", f"{{{_ATOM}}}updated",
            f"{{{_DC}}}date",
        ])
        pub_date = _parse_date(date_raw) or datetime.now(timezone.utc)

        out.append(RSSArticle(
            title=title,
            description=desc[:500],  # keep short — keyword scoring only needs this
            link=link,
            source_name=source_name,
            pub_date=pub_date,
        ))

    return out


def fetch_for_date(date_str: str) -> list[RSSArticle]:
    target = datetime.strptime(date_str, "%Y-%m-%d").date()

    all_articles: list[RSSArticle] = []
    for name, url in FEEDS:
        all_articles.extend(_fetch(name, url))

    filtered = [a for a in all_articles if a.pub_date.date() == target]

    if not filtered:
        for delta in [1, 2, 3, 7]:
            window = {target - timedelta(days=d) for d in range(delta + 1)}
            window |= {target + timedelta(days=d) for d in range(delta + 1)}
            filtered = [a for a in all_articles if a.pub_date.date() in window]
            if filtered:
                break

    seen: set[str] = set()
    unique: list[RSSArticle] = []
    for a in filtered:
        key = re.sub(r"\W+", "", a.title.lower())[:50]
        if key not in seen:
            seen.add(key)
            unique.append(a)

    return unique[:15]
