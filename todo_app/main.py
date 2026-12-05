from contextlib import asynccontextmanager
from pathlib import Path
import os
import sqlite3
from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

# Путь к базе: по умолчанию /app/data/todo.db (монтируется как том в Docker)
DB_PATH = Path(os.getenv("DB_PATH", "/app/data/todo.db"))


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    # Создаём директорию и таблицу при старте приложения, если их ещё нет
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                completed INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="ToDo Service", lifespan=lifespan)


class ItemCreate(BaseModel):
    title: str = Field(..., min_length=1)
    description: Optional[str] = None
    completed: bool = False


class ItemUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1)
    description: Optional[str] = None
    completed: Optional[bool] = None


class ItemOut(BaseModel):
    id: int
    title: str
    description: Optional[str]
    completed: bool


def row_to_out(row: sqlite3.Row) -> ItemOut:
    return ItemOut(
        id=row["id"],
        title=row["title"],
        description=row["description"],
        completed=bool(row["completed"]),
    )


@app.post("/items", response_model=ItemOut, status_code=201)
def create_item(item: ItemCreate):
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO items (title, description, completed) VALUES (?, ?, ?)",
            (item.title, item.description, int(item.completed)),
        )
        conn.commit()
        item_id = cur.lastrowid
        row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    return row_to_out(row)


@app.get("/items", response_model=list[ItemOut])
def get_items():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM items ORDER BY id ASC").fetchall()
    return [row_to_out(r) for r in rows]


@app.get("/items/{item_id}", response_model=ItemOut)
def get_item(item_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return row_to_out(row)


@app.put("/items/{item_id}", response_model=ItemOut)
def update_item(item_id: int, data: ItemUpdate):
    with get_db() as conn:
        current = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if current is None:
            raise HTTPException(status_code=404, detail="Задача не найдена")

        title = data.title if data.title is not None else current["title"]
        description = data.description if data.description is not None else current["description"]
        completed = int(data.completed) if data.completed is not None else current["completed"]

        conn.execute(
            "UPDATE items SET title = ?, description = ?, completed = ? WHERE id = ?",
            (title, description, completed, item_id),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    return row_to_out(updated)


@app.delete("/items/{item_id}", status_code=204)
def delete_item(item_id: int):
    with get_db() as conn:
        cur = conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
        conn.commit()
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return None