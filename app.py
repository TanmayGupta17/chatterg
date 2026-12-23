"""ChatterG web app."""
import logging
import os
import time
from collections import defaultdict, deque
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from chatterg.answer import AnswerEngine
from chatterg.db import SeedData
from chatterg.llm import LLMUnavailable, LLMWriter
from chatterg.rules import has_personal_data
from chatterg.search import PassageSearch
from chatterg.store import new_id, open_store, valid_id

ROOT = Path(__file__).resolve().parent
log = logging.getLogger("chatterg")
app = FastAPI(title="ChatterG", docs_url=None, redoc_url=None, openapi_url=None)

RATE_LIMIT, RATE_WINDOW = 20, 60  # questions per visitor per minute, per server instance
_recent: dict[str, deque] = defaultdict(deque)


class Question(BaseModel):
    question: str = Field(max_length=300)


@lru_cache(maxsize=1)
def engine() -> AnswerEngine:
    return AnswerEngine(SeedData(), PassageSearch(), LLMWriter.from_env())


@lru_cache(maxsize=1)
def store():
    return open_store()


def allow(visitor: str) -> bool:
    now = time.monotonic()
    if len(_recent) > 5000:
        _recent.clear()
    times = _recent[visitor]
    while times and now - times[0] > RATE_WINDOW:
        times.popleft()
    if len(times) >= RATE_LIMIT:
        return False
    times.append(now)
    return True


def to_view(result: dict) -> dict:
    """Join a saved result to the source it was written from."""
    seed = engine().seed
    source_id = result["educationalSourceId"]
    if result["passageId"]:
        source_id = seed.passage(result["passageId"])["sourceId"]
    source = seed.source(source_id) if source_id else None
    return {
        "id": result["id"],
        "question": result["questionText"],
        "outcome": result["outcome"],
        "answer": result["answerText"],
        "source": source and {k: source[k] for k in ("title", "url", "lastUpdatedOn")},
    }


def error(status: int, code: str) -> JSONResponse:
    return JSONResponse({"error": code}, status_code=status, headers={"Cache-Control": "no-store"})


@app.post("/api/questions")
async def ask(body: Question, request: Request):
    question = " ".join(body.question.split())
    if not question:
        return error(422, "empty")
    # Before anything is searched, saved, logged or sent to another service.
    if has_personal_data(question):
        return error(422, "personal_data")
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if not allow(forwarded or (request.client.host if request.client else "")):
        return error(429, "too_many")

    from starlette.concurrency import run_in_threadpool

    try:
        outcome = await run_in_threadpool(lambda: engine().answer(question))
    except LLMUnavailable:
        return error(503, "busy")
    if await request.is_disconnected():  # the user pressed Cancel
        return error(499, "cancelled")
    result = {
        "id": new_id(),
        "questionText": question,
        "answerText": None,
        "passageId": None,
        "educationalSourceId": None,
        **outcome,
    }
    try:
        await run_in_threadpool(store().save, result)
    except Exception as problem:  # storage is remote; never leak details or the question
        log.error("could not save result: %s", type(problem).__name__)
        return error(503, "unavailable")
    return JSONResponse(to_view(result), status_code=201, headers={"Cache-Control": "no-store"})


@app.get("/api/questions/{id_}")
def read(id_: str):
    if not valid_id(id_):
        raise HTTPException(404)
    try:
        result = store().get(id_)
    except Exception as problem:
        log.error("could not read result: %s", type(problem).__name__)
        return error(503, "unavailable")
    if result is None:
        raise HTTPException(404)
    return to_view(result)


@lru_cache(maxsize=1)
def page_html() -> str:
    """The page says who processes questions, so it needs to know whether an LLM is on."""
    html = (ROOT / "chatterg" / "index.html").read_text(encoding="utf8")
    if LLMWriter.from_env() is None:
        return html
    provider = "another AI service" if os.environ.get("LLM_BASE_URL") else "Google Gemini"
    return html.replace("<body>", f'<body data-ai="{provider}">')


@app.get("/")
@app.get("/q/{id_}")
def page(id_: str = ""):
    return HTMLResponse(
        page_html(),
        headers={
            "Content-Security-Policy": (
                "default-src 'self'; style-src 'self' https://fonts.googleapis.com; "
                "font-src https://fonts.gstatic.com; img-src 'self' data: blob:; "
                "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
            ),
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
        },
    )


# Vercel serves public/ from its CDN. This covers local development.
if (ROOT / "public").is_dir():
    app.mount("/", StaticFiles(directory=ROOT / "public"), name="public")
