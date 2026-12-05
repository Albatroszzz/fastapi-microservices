from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
import os
import secrets
import sqlite3

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

DB_PATH = Path(os.getenv("DB_PATH", "/app/data/shorturl.db"))


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS urls (
                short_id TEXT PRIMARY KEY,
                full_url TEXT NOT NULL,
                created_at TEXT NOT NULL,
                clicks INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Short URL Service", lifespan=lifespan)


class ShortenIn(BaseModel):
    url: str = Field(..., min_length=1)


class ShortenOut(BaseModel):
    short_id: str
    short_url: str
    url: str


class StatsOut(BaseModel):
    short_id: str
    url: str
    created_at: str
    clicks: int


def normalize_url(raw: str) -> str:
    value = raw.strip()
    if not (value.startswith("http://") or value.startswith("https://")):
        value = "https://" + value
    return value


def make_short_id(conn: sqlite3.Connection, size: int = 6) -> str:
    while True:
        code = secrets.token_urlsafe(6)[:size]
        exists = conn.execute("SELECT 1 FROM urls WHERE short_id = ?", (code,)).fetchone()
        if exists is None:
            return code


@app.post("/shorten", response_model=ShortenOut, status_code=201)
def shorten_url(payload: ShortenIn, request: Request):
    full_url = normalize_url(payload.url)
    created_at = datetime.now(timezone.utc).isoformat()

    with get_db() as conn:
        short_id = make_short_id(conn)
        conn.execute(
            "INSERT INTO urls (short_id, full_url, created_at, clicks) VALUES (?, ?, ?, 0)",
            (short_id, full_url, created_at),
        )
        conn.commit()

    base = str(request.base_url).rstrip("/")
    return ShortenOut(
        short_id=short_id,
        short_url=f"{base}/{short_id}",
        url=full_url,
    )


@app.get("/stats/{short_id}", response_model=StatsOut)
def link_stats(short_id: str):
    with get_db() as conn:
        row = conn.execute(
            "SELECT short_id, full_url, created_at, clicks FROM urls WHERE short_id = ?",
            (short_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Ссылка не найдена")
    return StatsOut(
        short_id=row["short_id"],
        url=row["full_url"],
        created_at=row["created_at"],
        clicks=row["clicks"],
    )


@app.get("/{short_id}")
def redirect_url(short_id: str):
    with get_db() as conn:
        row = conn.execute(
            "SELECT full_url FROM urls WHERE short_id = ?",
            (short_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Ссылка не найдена")
        conn.execute(
            "UPDATE urls SET clicks = clicks + 1 WHERE short_id = ?",
            (short_id,),
        )
        conn.commit()
    return RedirectResponse(url=row["full_url"], status_code=307)