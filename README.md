# Cyber News Intelligence Dashboard

A dashboard that fetches, ranks, and deeply analyzes cybersecurity news for any
date — built on Groq AI (free tier) + pure Python RSS parsing.

## Architecture

```
                        ┌──────────────────────────────────────────────┐
  date  ──────────────► │ 1. RSS FETCHER  (pure Python, 0 API calls)  │
                        │    — pulls 10 curated RSS feeds, filters     │
                        │      by date, deduplicates                   │
                        └──────────────┬───────────────────────────────┘
                                       │ raw article list
                        ┌──────────────▼───────────────────────────────┐
                        │ 2. RANKER  (pure Python, 0 API calls)        │
                        │    — keyword scoring: severity, buzz,        │
                        │      threat type, deep-dive source boost     │
                        └──────────────┬───────────────────────────────┘
                                       │ ranked feed (left panel)
  story click ────────► ┌──────────────▼───────────────────────────────┐
                        │ 3. ARTICLE FETCHER  (BeautifulSoup, 0 API)  │
                        │    — downloads full article body (~8,000     │
                        │      chars); falls back to RSS blurb         │
                        └──────────────┬───────────────────────────────┘
                                       │ full article text
                        ┌──────────────▼───────────────────────────────┐
                        │ 4. CONCEPT EXTRACTOR  (1 Groq call)         │
                        │    — llama-3.3-70b-versatile produces:       │
                        │      summary, SOC report, concepts glossary  │
                        └──────────────────────────────────────────────┘
                                       │
                  center panel (summary + deep technical)
                  right panel (clickable cyber concepts)
```

Steps 1–2 run on **SCAN** (zero API calls, instant).
Step 3–4 run on **story click** (one Groq call, result cached forever).

## Setup

```powershell
# 1. Install dependencies (Python 3.10+)
pip install -r requirements.txt

# 2. Configure your API key
copy .env.example .env
# Edit .env and paste your free key from https://console.groq.com

# 3. Run
uvicorn server:app --reload

# 4. Open
# http://localhost:8000
```

## Using the dashboard

1. **Pick a date** and hit **SCAN** — RSS feeds are fetched and ranked instantly
   (no API calls). The threat feed populates sorted by severity + buzz.
2. **Click a story** — the full article is downloaded and sent to Groq.
   The center panel shows a **Summary** and a **Deep Technical Explanation**
   (SOC-style report with MITRE ATT&CK, IOCs, detection rules, etc.).
   The right panel shows a **Cyber Concepts** glossary.
3. **Click any concept** — a card slides in with its definition.
   Hit **AGENT DEEP DIVE** for a longer 250–400 word briefing (1 Groq call, cached).
4. **Select any text** in the analysis — an inline explanation card appears
   (1 Groq call, cached by term).
5. **⟳ RESCAN** forces all feeds to re-fetch, ignoring the cache.

## API

| Endpoint | Description |
|---|---|
| `GET /api/news?date=YYYY-MM-DD[&refresh=true]` | Ranked news list for a date |
| `GET /api/news/{id}/analysis?date=YYYY-MM-DD` | Summary, technical breakdown, concepts |
| `POST /api/concepts/deep-dive` `{term, context}` | On-demand concept deep-dive |
| `POST /api/concepts/explain` `{term, context}` | On-demand term explanation |

## Demo without an API key

The repo ships with cached analysis entries so you can try the UI before
configuring a key. Scan the dates already present in the `cache/` folder
(e.g. **2026-06-13** or **2026-06-14**) — the ranked feed loads from cache
with zero API calls, and clicking a pre-cached story also costs nothing.

## Cost notes

Uses the **Groq free tier** (`llama-3.3-70b-versatile`):
- News scan: **0 API calls** — pure Python RSS + keyword ranking
- Story analysis: **1 Groq call** (~6,000 tokens total), cached on disk
- Term explanation / deep-dive: **1 Groq call each**, cached by term

Free tier limits: 14,400 RPD / 30 RPM / ~6,000 TPM. Normal reading pace
never reaches them; back-to-back analyses in the same minute may hit TPM
briefly — the app retries automatically.
