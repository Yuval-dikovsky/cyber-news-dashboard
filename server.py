"""Cyber News Intelligence Dashboard — FastAPI server.

Run:  uvicorn server:app --reload
Then open http://localhost:8000
"""

import logging

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agents import orchestrator

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("dashboard")

app = FastAPI(title="Cyber News Intelligence Dashboard")


@app.middleware("http")
async def no_cache(request, call_next):
    """Never let the browser serve a stale app.js/styles.css/index.html — the
    UI changes often, and a cached old script against a new page silently breaks
    event wiring. Force revalidation on every request."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


class DeepDiveRequest(BaseModel):
    term: str
    context: str = ""


class ExplainRequest(BaseModel):
    term: str
    context: str = ""


@app.get("/api/news")
def api_news(date: str, refresh: bool = False):
    try:
        log.info("News scan: %s (refresh=%s)", date, refresh)
        return orchestrator.get_news(date, refresh=refresh)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        log.exception("News scan failed for %s", date)
        raise HTTPException(status_code=502, detail=f"Agent pipeline failed: {e}")


@app.get("/api/news/{item_id}/analysis")
def api_analysis(item_id: str, date: str, refresh: bool = False):
    try:
        log.info("Analysis: %s / %s", date, item_id)
        return orchestrator.get_analysis(date, item_id, refresh=refresh)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        log.exception("Analysis failed for %s / %s", date, item_id)
        raise HTTPException(status_code=502, detail=f"Agent pipeline failed: {e}")


@app.post("/api/concepts/deep-dive")
def api_deep_dive(req: DeepDiveRequest):
    if not req.term.strip():
        raise HTTPException(status_code=400, detail="term is required")
    try:
        markdown = orchestrator.concept_deep_dive(req.term.strip(), req.context)
        return {"term": req.term, "markdown": markdown}
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        log.exception("Deep dive failed for %s", req.term)
        raise HTTPException(status_code=502, detail=f"Agent call failed: {e}")


@app.post("/api/concepts/explain")
def api_explain(req: ExplainRequest):
    """On-demand explanation for any selected text in the analysis panels."""
    term = req.term.strip()
    if not term:
        raise HTTPException(status_code=400, detail="term is required")
    if len(term) > 120:
        raise HTTPException(status_code=400, detail="Selected text too long (max 120 chars)")
    try:
        markdown = orchestrator.explain_term(term, req.context)
        return {"term": term, "markdown": markdown}
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        log.exception("Explain failed for %r", term)
        raise HTTPException(status_code=502, detail=f"Agent call failed: {e}")


app.mount("/", StaticFiles(directory="static", html=True), name="static")
