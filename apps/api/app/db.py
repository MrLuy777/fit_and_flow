import sqlite3
from pathlib import Path
from typing import Iterator

MIGRATIONS: list[tuple[str, str]] = [
    (
        "001_create_tasks",
        """
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 1,
            title TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'daily',
            completed INTEGER NOT NULL DEFAULT 0,
            due_date TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_tasks_user ON tasks(user_id);
        CREATE INDEX IF NOT EXISTS idx_tasks_category ON tasks(category);
        CREATE INDEX IF NOT EXISTS idx_tasks_completed ON tasks(completed);
        """,
    ),
]


def get_connection(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_database(db_path: str | Path) -> None:
    if str(db_path) != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    conn = get_connection(db_path)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                id TEXT PRIMARY KEY,
                applied_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            """
        )

        # Ensure user_id column exists if upgrading from an older v0.1 database
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(tasks);").fetchall()}
        if cols and "user_id" not in cols:
            conn.execute("ALTER TABLE tasks ADD COLUMN user_id INTEGER NOT NULL DEFAULT 1;")

        applied = {
            row["id"]
            for row in conn.execute("SELECT id FROM schema_migrations;").fetchall()
        }

        for migration_id, sql in MIGRATIONS:
            if migration_id not in applied:
                with conn:
                    conn.executescript(sql)
                    conn.execute(
                        "INSERT INTO schema_migrations (id) VALUES (?);",
                        (migration_id,),
                    )
    finally:
        conn.close()


def db_session(db_path: str | Path) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        yield conn
    finally:
        conn.close()
