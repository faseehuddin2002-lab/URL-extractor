import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db
from .extract import extract
from .fetch import FetchError, InvalidURL, fetch_html, validate_url

log = logging.getLogger("extractor")
STATIC = os.path.join(os.path.dirname(__file__), "..", "static")


@asynccontextmanager
async def lifespan(_):
    db.init_db()
    yield


app = FastAPI(title="URL Content Extractor", lifespan=lifespan)

class ExtractRequest(BaseModel):
    url: str


def _run(raw_url: str) -> dict:
    url = validate_url(raw_url)  # raises InvalidURL -> 422, nothing stored
    rec = {"requested_url": url, "final_url": None, "canonical_url": None, "title": None,
           "content": None, "word_count": 0, "status": "fetch_error", "error": None,
           "http_status": None, "content_type": None, "metadata": {}}
    try:
        final_url, html, code, ctype = fetch_html(url)
        rec.update(final_url=final_url, http_status=code, content_type=ctype)
        out = extract(html, final_url)
        rec.update(title=out["title"], canonical_url=out["canonical_url"],
                   content=out["content"], metadata=out["metadata"],
                   word_count=len(out["content"].split()))
        if rec["word_count"] == 0:
            rec.update(status="empty", error="No readable text could be extracted (page may be "
                       "JavaScript-rendered, empty, or blocked).")
        else:
            rec["status"] = "success"
    except InvalidURL:
        raise
    except FetchError as e:
        rec.update(status="fetch_error", error=str(e), http_status=e.http_status)
    except Exception:
        log.exception("extraction failed")
        rec.update(status="fetch_error", error="The page could not be parsed.")
    return db.insert(rec)


@app.post("/api/extract")
async def api_extract(req: ExtractRequest):
    try:
        return await run_in_threadpool(_run, req.url)
    except InvalidURL as e:
        raise HTTPException(422, str(e))


@app.get("/api/extractions")
async def api_list(limit: int = 25):
    return await run_in_threadpool(db.list_recent, max(1, min(limit, 100)))


@app.get("/api/extractions/{rec_id}")
async def api_get(rec_id: int):
    row = await run_in_threadpool(db.get, rec_id)
    if not row:
        raise HTTPException(404, "Record not found.")
    return row


@app.get("/healthz")
async def healthz():
    await run_in_threadpool(lambda: db.connect().close())
    return {"ok": True}


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
async def index():
    return FileResponse(os.path.join(STATIC, "index.html"))
