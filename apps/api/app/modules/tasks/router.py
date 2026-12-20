import sqlite3
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from app.db import get_connection
from app.schemas.common import ok_response

TaskCategory = Literal["daily", "fitness", "diet", "other"]


class CreateTaskRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    category: TaskCategory = "daily"
    dueDate: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class UpdateTaskRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    category: Optional[TaskCategory] = None
    completed: Optional[bool] = None
    dueDate: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


def _row_to_task(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "userId": row["user_id"],
        "title": row["title"],
        "category": row["category"],
        "completed": bool(row["completed"]),
        "dueDate": row["due_date"],
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }


def _get_db(request: Request):
    conn = get_connection(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


router = APIRouter(prefix="/api/tasks", tags=["tasks"])


@router.get("")
def list_tasks(
    category: Optional[TaskCategory] = Query(default=None),
    db: sqlite3.Connection = Depends(_get_db),
):
    # Default user_id=1 for single-user self-hosted mode; ready for multi-user JWT
    if category:
        rows = db.execute(
            """
            SELECT * FROM tasks
            WHERE user_id = 1 AND category = ?
            ORDER BY completed ASC, id DESC
            """,
            (category,),
        ).fetchall()
    else:
        rows = db.execute(
            """
            SELECT * FROM tasks
            WHERE user_id = 1
            ORDER BY completed ASC, id DESC
            """
        ).fetchall()

    return ok_response([_row_to_task(r) for r in rows])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_task(
    payload: CreateTaskRequest,
    db: sqlite3.Connection = Depends(_get_db),
):
    title = payload.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="标题不能为空")

    with db:
        cur = db.execute(
            """
            INSERT INTO tasks (user_id, title, category, due_date)
            VALUES (1, ?, ?, ?)
            """,
            (title, payload.category, payload.dueDate),
        )
        row = db.execute(
            "SELECT * FROM tasks WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()

    return ok_response(_row_to_task(row))


@router.patch("/{task_id}")
def update_task(
    task_id: int,
    payload: UpdateTaskRequest,
    db: sqlite3.Connection = Depends(_get_db),
):
    existing = db.execute(
        "SELECT * FROM tasks WHERE id = ? AND user_id = 1",
        (task_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="任务不存在")

    data = payload.model_dump(exclude_unset=True)
    next_title = data.get("title", existing["title"]).strip()
    next_category = data.get("category", existing["category"])
    next_completed = (
        int(data["completed"]) if "completed" in data and data["completed"] is not None else existing["completed"]
    )
    next_due_date = data["dueDate"] if "dueDate" in data else existing["due_date"]

    with db:
        db.execute(
            """
            UPDATE tasks
            SET title = ?, category = ?, completed = ?, due_date = ?, updated_at = datetime('now')
            WHERE id = ? AND user_id = 1
            """,
            (next_title, next_category, next_completed, next_due_date, task_id),
        )
        updated = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()

    return ok_response(_row_to_task(updated))


@router.delete("/{task_id}")
def delete_task(task_id: int, db: sqlite3.Connection = Depends(_get_db)):
    with db:
        cur = db.execute(
            "DELETE FROM tasks WHERE id = ? AND user_id = 1",
            (task_id,),
        )
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="任务不存在")
    return ok_response({"deleted": True, "id": task_id})
