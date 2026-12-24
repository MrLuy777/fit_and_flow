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
    (
        "002_create_exercises_and_workouts",
        """
        CREATE TABLE IF NOT EXISTS exercises (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 1,
            name TEXT NOT NULL,
            muscle_group TEXT NOT NULL,
            equipment TEXT NOT NULL,
            metric_type TEXT NOT NULL DEFAULT 'weighted_reps',
            cues_json TEXT NOT NULL DEFAULT '[]',
            common_mistakes_json TEXT NOT NULL DEFAULT '[]',
            notes TEXT NOT NULL DEFAULT '',
            video_path TEXT,
            video_mime TEXT,
            is_archived INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_exercises_user_archived ON exercises(user_id, is_archived);
        CREATE INDEX IF NOT EXISTS idx_exercises_muscle ON exercises(muscle_group);
        CREATE INDEX IF NOT EXISTS idx_exercises_equipment ON exercises(equipment);

        CREATE TABLE IF NOT EXISTS workout_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 1,
            session_date TEXT NOT NULL,
            title TEXT NOT NULL DEFAULT '今日训练',
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(user_id, session_date)
        );
        CREATE INDEX IF NOT EXISTS idx_workout_sessions_user_date ON workout_sessions(user_id, session_date DESC);

        CREATE TABLE IF NOT EXISTS workout_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 1,
            session_id INTEGER NOT NULL REFERENCES workout_sessions(id) ON DELETE CASCADE,
            exercise_id INTEGER NOT NULL REFERENCES exercises(id) ON DELETE RESTRICT,
            sort_order INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_workout_entries_session ON workout_entries(session_id, sort_order);
        CREATE INDEX IF NOT EXISTS idx_workout_entries_exercise ON workout_entries(exercise_id);

        CREATE TABLE IF NOT EXISTS workout_sets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 1,
            entry_id INTEGER NOT NULL REFERENCES workout_entries(id) ON DELETE CASCADE,
            set_order INTEGER NOT NULL DEFAULT 1,
            weight_kg REAL,
            reps INTEGER,
            duration_sec INTEGER,
            distance_m REAL,
            completed INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_workout_sets_entry ON workout_sets(entry_id, set_order);
        CREATE INDEX IF NOT EXISTS idx_workout_sets_completed ON workout_sets(completed);
        """,
    ),
    (
        "003_create_video_imports",
        """
        CREATE TABLE IF NOT EXISTS video_imports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 1,
            source_type TEXT NOT NULL DEFAULT 'douyin_url',
            share_text TEXT NOT NULL DEFAULT '',
            source_url TEXT NOT NULL DEFAULT '',
            resolved_url TEXT,
            title TEXT NOT NULL DEFAULT '',
            author TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pending',
            error_message TEXT NOT NULL DEFAULT '',
            video_path TEXT,
            video_mime TEXT,
            thumbnail_path TEXT,
            duration_sec REAL,
            width INTEGER,
            height INTEGER,
            file_size_bytes INTEGER,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_video_imports_user_created ON video_imports(user_id, id DESC);
        """,
    ),
    (
        "004_create_exercise_drafts",
        """
        CREATE TABLE IF NOT EXISTS exercise_drafts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 1,
            import_id INTEGER NOT NULL REFERENCES video_imports(id) ON DELETE CASCADE,
            sort_order INTEGER NOT NULL DEFAULT 1,
            name TEXT NOT NULL,
            muscle_group TEXT NOT NULL DEFAULT 'full_body',
            equipment TEXT NOT NULL DEFAULT '其他',
            metric_type TEXT NOT NULL DEFAULT 'weighted_reps',
            cues_json TEXT NOT NULL DEFAULT '[]',
            common_mistakes_json TEXT NOT NULL DEFAULT '[]',
            notes TEXT NOT NULL DEFAULT '',
            start_sec REAL,
            end_sec REAL,
            clip_path TEXT,
            matched_exercise_id INTEGER REFERENCES exercises(id) ON DELETE SET NULL,
            review_status TEXT NOT NULL DEFAULT 'pending',
            approved_exercise_id INTEGER REFERENCES exercises(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_exercise_drafts_import ON exercise_drafts(import_id, sort_order);
        CREATE INDEX IF NOT EXISTS idx_exercise_drafts_status ON exercise_drafts(review_status);
        """,
    ),
    (
        "005_add_import_transcript",
        """
        ALTER TABLE video_imports ADD COLUMN transcript_json TEXT NOT NULL DEFAULT '[]';
        """,
    ),
    (
        "006_add_import_metadata",
        """
        ALTER TABLE video_imports ADD COLUMN metadata_json TEXT NOT NULL DEFAULT '{}';
        """,
    ),
    (
        "007_add_import_progress",
        """
        ALTER TABLE video_imports ADD COLUMN progress_message TEXT NOT NULL DEFAULT '';
        ALTER TABLE video_imports ADD COLUMN progress_logs_json TEXT NOT NULL DEFAULT '[]';
        """,
    ),
    (
        "008_add_exercise_category",
        """
        ALTER TABLE exercises ADD COLUMN category TEXT NOT NULL DEFAULT 'strength';
        CREATE INDEX IF NOT EXISTS idx_exercises_category ON exercises(category);
        ALTER TABLE exercise_drafts ADD COLUMN category TEXT NOT NULL DEFAULT 'strength';
        """,
    ),
    (
        "009_workout_plans_and_session_timer",
        """
        PRAGMA foreign_keys = OFF;

        CREATE TABLE IF NOT EXISTS workout_plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 1,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            sort_order INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_workout_plans_user_order
            ON workout_plans(user_id, sort_order, id);

        CREATE TABLE IF NOT EXISTS workout_plan_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 1,
            plan_id INTEGER NOT NULL REFERENCES workout_plans(id) ON DELETE CASCADE,
            exercise_id INTEGER NOT NULL REFERENCES exercises(id) ON DELETE CASCADE,
            sort_order INTEGER NOT NULL DEFAULT 1,
            target_sets INTEGER NOT NULL DEFAULT 3,
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_workout_plan_items_plan
            ON workout_plan_items(plan_id, sort_order, id);
        CREATE INDEX IF NOT EXISTS idx_workout_plan_items_exercise
            ON workout_plan_items(exercise_id);

        CREATE TABLE workout_sessions_v2 (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 1,
            session_date TEXT NOT NULL,
            title TEXT NOT NULL DEFAULT '今日训练',
            notes TEXT NOT NULL DEFAULT '',
            plan_id INTEGER REFERENCES workout_plans(id) ON DELETE SET NULL,
            status TEXT NOT NULL DEFAULT 'in_progress',
            started_at TEXT,
            ended_at TEXT,
            active_started_at REAL,
            accumulated_sec INTEGER NOT NULL DEFAULT 0,
            duration_sec INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        INSERT INTO workout_sessions_v2 (
            id, user_id, session_date, title, notes, status,
            accumulated_sec, duration_sec, created_at, updated_at
        )
        SELECT
            id, user_id, session_date, title, notes, 'completed',
            0, 0, created_at, updated_at
        FROM workout_sessions;

        DROP TABLE workout_sessions;
        ALTER TABLE workout_sessions_v2 RENAME TO workout_sessions;

        CREATE INDEX IF NOT EXISTS idx_workout_sessions_user_date
            ON workout_sessions(user_id, session_date DESC, id DESC);
        CREATE INDEX IF NOT EXISTS idx_workout_sessions_status
            ON workout_sessions(user_id, status, id DESC);

        PRAGMA foreign_keys = ON;
        """,
    ),
    (
        "010_plan_item_target_metrics",
        """
        ALTER TABLE workout_plan_items ADD COLUMN target_weight_kg REAL;
        ALTER TABLE workout_plan_items ADD COLUMN target_reps INTEGER;
        ALTER TABLE workout_plan_items ADD COLUMN target_duration_sec INTEGER;
        ALTER TABLE workout_plan_items ADD COLUMN target_distance_m REAL;
        """,
    ),
    (
        "011_create_foods_and_diet",
        """
        CREATE TABLE IF NOT EXISTS foods (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 1,
            name TEXT NOT NULL,
            brand TEXT NOT NULL DEFAULT '',
            category TEXT NOT NULL DEFAULT 'other',
            basis_type TEXT NOT NULL DEFAULT 'per_100g',
            basis_amount REAL NOT NULL DEFAULT 100.0,
            basis_unit TEXT NOT NULL DEFAULT 'g',
            serving_size REAL,
            serving_unit TEXT NOT NULL DEFAULT '份',
            energy_kj REAL,
            calories REAL NOT NULL DEFAULT 0,
            protein_g REAL NOT NULL DEFAULT 0,
            fat_g REAL NOT NULL DEFAULT 0,
            carbs_g REAL NOT NULL DEFAULT 0,
            fiber_g REAL,
            sugar_g REAL,
            sodium_mg REAL,
            image_path TEXT,
            image_mime TEXT,
            raw_ocr_json TEXT NOT NULL DEFAULT '{}',
            notes TEXT NOT NULL DEFAULT '',
            eat_count INTEGER NOT NULL DEFAULT 0,
            last_eaten_at TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_foods_user_eaten ON foods(user_id, last_eaten_at DESC, id DESC);
        CREATE INDEX IF NOT EXISTS idx_foods_category ON foods(category);

        CREATE TABLE IF NOT EXISTS diet_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 1,
            log_date TEXT NOT NULL,
            meal_type TEXT NOT NULL DEFAULT 'snack',
            food_id INTEGER REFERENCES foods(id) ON DELETE SET NULL,
            food_name TEXT NOT NULL,
            amount REAL NOT NULL DEFAULT 100.0,
            unit TEXT NOT NULL DEFAULT 'g',
            calories REAL NOT NULL DEFAULT 0,
            protein_g REAL NOT NULL DEFAULT 0,
            fat_g REAL NOT NULL DEFAULT 0,
            carbs_g REAL NOT NULL DEFAULT 0,
            fiber_g REAL,
            sodium_mg REAL,
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_diet_logs_user_date ON diet_logs(user_id, log_date DESC, id DESC);
        CREATE INDEX IF NOT EXISTS idx_diet_logs_food ON diet_logs(food_id);

        CREATE TABLE IF NOT EXISTS diet_goals (
            user_id INTEGER PRIMARY KEY,
            calories_target REAL NOT NULL DEFAULT 2000,
            protein_g_target REAL NOT NULL DEFAULT 130,
            carbs_g_target REAL NOT NULL DEFAULT 220,
            fat_g_target REAL NOT NULL DEFAULT 60,
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        """,
    ),
    (
        "012_add_food_traffic_light",
        """
        ALTER TABLE foods ADD COLUMN traffic_light TEXT NOT NULL DEFAULT 'yellow';
        CREATE INDEX IF NOT EXISTS idx_foods_traffic_light ON foods(traffic_light);
        """,
    ),
    (
        "013_body_weights_and_macro_plan",
        """
        CREATE TABLE IF NOT EXISTS body_weights (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 1,
            log_date TEXT NOT NULL,
            weight_kg REAL NOT NULL,
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(user_id, log_date)
        );
        CREATE INDEX IF NOT EXISTS idx_body_weights_user_date
            ON body_weights(user_id, log_date DESC, id DESC);

        ALTER TABLE diet_goals ADD COLUMN plan_name TEXT NOT NULL DEFAULT '标准均衡方案';
        ALTER TABLE diet_goals ADD COLUMN protein_per_kg REAL NOT NULL DEFAULT 1.8;
        ALTER TABLE diet_goals ADD COLUMN carbs_per_kg REAL NOT NULL DEFAULT 3.0;
        ALTER TABLE diet_goals ADD COLUMN fat_per_kg REAL NOT NULL DEFAULT 0.8;
        ALTER TABLE diet_goals ADD COLUMN use_weight_plan INTEGER NOT NULL DEFAULT 1;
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
