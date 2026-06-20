# Cyber News Intelligence Dashboard

**Status:** ✅ Complete and deployed  
**Stack:** Python FastAPI + Groq AI + BeautifulSoup (article fetch) + Vanilla HTML/CSS/JS + Prism  
**Free tier:** Yes — uses Groq free tier (30 RPM, 14,400 RPD, ~6,000 TPM)

## Quick start
```bash
cd C:\Users\User\Desktop\Claude
pip install -r requirements.txt
# Add your Groq API key to .env (get one free at https://console.groq.com — no credit card)
uvicorn server:app --reload
# Open http://localhost:8000
```

## Architecture

- **Backend (Python agents):**
  - `agents/rss_fetcher.py` — Fetches 10 curated RSS feeds: 4 daily-news (Bleeping Computer, The Hacker News, Krebs, ESET) + 6 deep-dive research blogs (The DFIR Report, Huntress, Check Point Research, CrowdStrike, Akamai, Malwarebytes)
  - `agents/ranker.py` — Pure keyword scoring (0 API calls, instant). Scores severity/buzz, categorizes threat type
  - `agents/article_fetcher.py` — On story click, downloads the full article page (BeautifulSoup + stdlib `html.parser`) and extracts the body + code blocks (~8,000 chars). Falls back silently to the RSS blurb if a site blocks scraping
  - `agents/concept_extractor.py` — Single Groq call: reads the full article → outputs summary + SOC-style technical investigation (with real commands/IOCs/detection rules) + glossary
  - `agents/orchestrator.py` — Manages caching & workflows; enriches each story with the full article body before analysis
  - `agents/groq_client.py` — Groq SDK wrapper with rate-limit backoff (2s call gap, retry-after handling, max_tokens caps) + JSON salvage for llama's invalid-escape (`\'`) 400s

- **Frontend:**
  - `static/index.html` — Three-panel layout: threat feed | analysis | concepts
  - `static/styles.css` — Terminal aesthetic (dark #0b0f14, green #3ddc97, cyan #41b6e6)
  - `static/app.js` — API calls, markdown rendering (fenced code → Prism), text selection → explain tooltip, inline stackable explanation/concept cards (`explainInto` / `appendConceptCard`; the old glossary slide-over was removed)
  - Code blocks are syntax-highlighted via **Prism** (loaded from CDN in `index.html`); the renderer captures the language tag and emits `<code class="language-…">`

- **Server:**
  - `server.py` — FastAPI endpoints: `/api/news`, `/api/news/{id}/analysis`, `/api/concepts/explain`, `/api/concepts/deep-dive`

## How it works

1. **Pick a date & SCAN** (0 API calls)
   - RSS feeds are fetched, keyword ranker scores them, cached instantly
   
2. **Click a story** (1 Groq call)
   - The **full article body is fetched** (~8,000 chars) so the model has real material — commands, IOCs, CVEs — not just the RSS blurb
   - Full article + title → Groq produces: summary (3-4 sentences) + a detailed SOC investigation report and the concepts glossary
   - The technical report is structured like a real SOC investigation: Executive Assessment, **Attack Chain mapped to MITRE ATT&CK** (tactic + technique IDs, with commands in fenced code blocks), **Cyber Kill Chain (Lockheed Martin, only the phases the article supports)**, IOCs, CVEs, Detection & Threat Hunting (Sigma/YARA/KQL), **Containment/Eradication/Recovery (NIST IR lifecycle)**, Hardening Recommendations
   - Result cached forever (the article fetch runs once per story)
   
3. **Select any word** in the analysis (or click a highlighted key term)
   - The explanation stacks **inline below the technical explanation** as a closeable card; multiple stack, and selecting a word *inside* a card explains it recursively
   - Cached on disk by term (`cache/explain_*.json`) — explaining the same word again costs zero Groq calls

4. **Click a concept** (right panel)
   - Its definition + technical note stack as an **inline, closeable card** in the concepts panel (0 API calls — the data is already in the analysis), with a **DEEP DIVE** button for an extended 250-400 word briefing (1 Groq call, cached per term)
   - Cards stack and are individually closeable; selecting text inside one explains it recursively (same as the analysis panel)

The **threat feed** shows each story's **source** (e.g. Bleeping Computer, The DFIR Report); the 6 deep-dive research blogs get a ranking boost (`ranker._DEEP_DIVE_BONUS`) so their longer write-ups float toward the top when present.

## Rate limiting

- **Model:** `llama-3.3-70b-versatile` via Groq (14,400 RPD, 30 RPM, ~6,000 TPM free)
- **Strategy:** 2-second gap before every API call + retry on `RateLimitError` (reads `retry_after`)
- **Token budget:** `run_json` capped at 4,500 output tokens (full SOC report + code), `run_text` at 350–800. Input is the fetched article (~2,000 tokens), so one analysis ≈ 6,800 tokens total — a single call stays under TPM; analyses are cached so repeat views cost nothing
- **Daily quota:** 14,400 requests — effectively never hit for personal use
- **Cache:** Disk-based (`cache/`); delete a file to force re-run

## Development notes

- **News scan is free** — pure Python keyword matching, zero LLM calls
- **Heading rendering** — `static/app.js` renders Markdown `#`–`######` headings; the model's `##` SOC sections become `<h4>` blocks
- **TPM is the binding limit, not RPD** — the SOC report is large, so two back-to-back analyses inside one minute can hit ~6,000 TPM and trigger a short backoff/retry. Normal reading pace never reaches it

## Future improvements

- Add Claude API as a higher-capacity alternative to Groq
- Persist glossary terms to a database (avoid re-explaining the same word)
- Add historical trend charts (stories per threat type over time)
- Mobile-optimized layout

## Troubleshooting

**Port 8000 in use?** Use `uvicorn server:app --port 8001 --reload`

**Groq 429 / rate-limit error?** App retries automatically using the `retry_after` value. If it persists, wait a minute — you likely hit the ~6,000 TPM per-minute ceiling from rapid analyses.

**No stories appearing?** Check RSS feeds are up. Try a different date or manually add test data to `cache/news_YYYY-MM-DD.json`

**Analysis looks truncated?** The SOC report is capped at 4,500 tokens by the `max_tokens` argument in `agents/concept_extractor.py` (`run_json(..., max_tokens=4500)`). Raise it if you want even longer reports.

**Report is thin / generic?** The article fetch probably failed (site blocked scraping or is JS-only) and it fell back to the short RSS blurb — try a different story. Bleeping Computer, The Hacker News, Krebs, DFIR Report, Huntress, and Malwarebytes fetch reliably; CrowdStrike/Akamai may 403.

**Don't see the research blogs (DFIR, Huntress, etc.)?** They post infrequently, and `SCAN` reads the cached news for that date. Hit **⟳ RESCAN** to re-fetch all 10 feeds, and remember they may have no post on a given day.

**Code blocks not colored?** Prism loads from a CDN — needs internet. Offline, code still renders in plain monospace.
