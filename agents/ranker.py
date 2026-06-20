"""Pure keyword ranker — zero LLM calls, instant, no quota usage."""
import re

from .models import NewsList, NewsItem

# (regex pattern, severity score)
_SEV_RULES: list[tuple[str, int]] = [
    (r"actively exploited|mass exploitation",     95),
    (r"zero[- ]day|0-?day",                       90),
    (r"remote code execution|\brce\b",             88),
    (r"supply[- ]chain attack",                    88),
    (r"critical infrastructure",                  85),
    (r"nation[- ]state|\bapt\b",                  82),
    (r"ransomware",                               82),
    (r"backdoor|rootkit",                         78),
    (r"data breach|records (leaked|exposed|stolen|compromised)", 72),
    (r"critical vulnerability|critical cve",      72),
    (r"\bcve-\d{4}-\d+",                          65),
    (r"\bexploit\b",                              68),
    (r"worm\b|botnet",                            65),
    (r"\bmalware\b|trojan|\brat\b",               62),
    (r"phishing|social engineering",              52),
    (r"vulnerability|security flaw|security bug", 52),
    (r"\bddos\b|denial.of.service",               52),
    (r"patch tuesday|security update|advisory",   32),
]

# (regex pattern, threat_type)
_TYPE_RULES: list[tuple[str, str]] = [
    (r"ransomware",                                                          "Ransomware"),
    (r"zero[- ]day|0-?day|unpatched",                                        "Zero-Day"),
    (r"\bapt\b|nation[- ]state|espionage|threat actor",                      "APT"),
    (r"supply[- ]chain",                                                     "Supply Chain"),
    (r"data breach|records (leaked|exposed|stolen)",                         "Data Breach"),
    (r"malware|trojan|worm\b|\brat\b|loader|stealer|infostealer|backdoor",   "Malware"),
    (r"phishing|spear[- ]phishing|business email compromise",                "Phishing"),
    (r"\bddos\b|denial.of.service",                                          "DDoS"),
    (r"cve-\d{4}|vulnerability|remote code|rce\b|bypass|privilege|injection","Vulnerability"),
    (r"advisory|patch|update|fix",                                           "Advisory"),
]

# Base buzz by source reputation
_SOURCE_BUZZ: dict[str, int] = {
    "bleeping computer": 85,
    "the hacker news":   80,
    "krebs on security": 78,
    "eset welivesecurity": 65,
    # Deep-dive research blogs — high signal, detailed write-ups
    "the dfir report": 90,
    "crowdstrike": 88,
    "check point research": 88,
    "huntress": 85,
    "akamai security research": 82,
    "malwarebytes": 80,
}

# Deep-dive research blogs publish long, detailed technical write-ups. Float
# their stories toward the top of the feed when present (added to the sort score).
_DEEP_DIVE_SOURCES: set[str] = {
    "the dfir report", "crowdstrike", "check point research",
    "huntress", "akamai security research", "malwarebytes",
}
_DEEP_DIVE_BONUS = 30


def _priority(item: NewsItem) -> int:
    bonus = _DEEP_DIVE_BONUS if item.source_name.lower() in _DEEP_DIVE_SOURCES else 0
    return item.severity + item.buzz + bonus

_BUZZ_BOOST_PATTERN = re.compile(
    r"critical|emergency|urgent|warning|widespread|massive|millions|thousands",
    re.I
)


def _score_severity(text: str) -> int:
    t = text.lower()
    for pat, score in _SEV_RULES:
        if re.search(pat, t):
            return score
    return 30


def _threat_type(text: str) -> str:
    t = text.lower()
    for pat, ttype in _TYPE_RULES:
        if re.search(pat, t):
            return ttype
    return "Advisory"


def _buzz(source_name: str, title: str) -> int:
    base = _SOURCE_BUZZ.get(source_name.lower(), 55)
    if _BUZZ_BOOST_PATTERN.search(title):
        base = min(100, base + 10)
    return base


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:60] or "story"


def _one_liner(title: str, desc: str) -> str:
    # Use first sentence of description if it's usable, otherwise title.
    first = re.split(r"(?<=[.!?])\s+", desc.strip())[0] if desc else ""
    return (first if 20 <= len(first) <= 180 else title)[:180]


def _affected(title: str, desc: str) -> str:
    text = f"{title} {desc}"
    for pat in [
        r"targeting (.{5,60}?)[\.,]",
        r"affecting (.{5,60}?)[\.,]",
        r"against (.{5,60}?)[\.,]",
        r"attack(?:ed|ing) (.{5,60}?)[\.,]",
    ]:
        m = re.search(pat, text, re.I)
        if m:
            return m.group(1).strip()[:100]
    return "Organizations worldwide"


def rank(articles: list[dict]) -> NewsList:
    if not articles:
        return NewsList(date="", items=[])

    items: list[NewsItem] = []
    seen: set[str] = set()

    for a in articles:
        title = a.get("title", "").strip()
        if not title:
            continue
        desc  = a.get("description", "")
        combo = f"{title} {desc}"

        slug = _slugify(title)
        base, n = slug, 1
        while slug in seen:
            slug = f"{base}-{n}"; n += 1
        seen.add(slug)

        items.append(NewsItem(
            id=slug,
            title=title,
            one_liner=_one_liner(title, desc),
            severity=_score_severity(combo),
            buzz=_buzz(a.get("source_name", ""), title),
            threat_type=_threat_type(combo),
            affected=_affected(title, desc),
            source_url=a.get("link", ""),
            source_name=a.get("source_name", ""),
            article_text=desc[:500],
        ))

    items.sort(key=_priority, reverse=True)
    return NewsList(date="", items=items)
