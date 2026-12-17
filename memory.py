"""SQLite-backed long-term memory for the assistant.

Everything lives in one file (winston.db) next to this script, so it
survives restarts. Tables:

    facts     - things worth remembering about you or the assistant
                (assistant_name, home_location, preferences, ...)
    projects  - conversation topics ("Shopping list", "Diet", "Health"...)
    messages  - every user/assistant message, tagged with its project
    items     - list entries (shopping items, to-dos, reminders) per project
"""

import os
import sqlite3
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "winston.db")

DEFAULT_FACTS = {
    "assistant_name": "Winston",
}

DEFAULT_PROJECTS = [
    ("General", "Small talk, general questions and anything that fits no other project."),
    ("To-do list", "Tasks and things the user needs to get done."),
    ("Shopping list", "Things the user wants to buy."),
    ("Reminders", "Things the user wants to be reminded about, often with a date or time."),
]


def now():
    return datetime.now().isoformat(timespec="seconds")


class Memory:
    def __init__(self, path=DB_PATH):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self._create_tables()
        self._seed()

    def _create_tables(self):
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS facts (
                key        TEXT PRIMARY KEY,
                value      TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS projects (
                id          INTEGER PRIMARY KEY,
                name        TEXT NOT NULL UNIQUE COLLATE NOCASE,
                description TEXT NOT NULL DEFAULT '',
                created_at  TEXT NOT NULL,
                updated_at  TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS messages (
                id         INTEGER PRIMARY KEY,
                project_id INTEGER NOT NULL REFERENCES projects(id),
                role       TEXT NOT NULL,
                content    TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS items (
                id         INTEGER PRIMARY KEY,
                project_id INTEGER NOT NULL REFERENCES projects(id),
                text       TEXT NOT NULL,
                done       INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_messages_project ON messages(project_id, id);
            CREATE INDEX IF NOT EXISTS idx_items_project ON items(project_id, done);
        """)
        self.db.commit()

    def _seed(self):
        for key, value in DEFAULT_FACTS.items():
            self.db.execute(
                "INSERT OR IGNORE INTO facts (key, value, updated_at) VALUES (?, ?, ?)",
                (key, value, now()),
            )
        for name, description in DEFAULT_PROJECTS:
            self.db.execute(
                "INSERT OR IGNORE INTO projects (name, description, created_at, updated_at) "
                "VALUES (?, ?, ?, ?)",
                (name, description, now(), now()),
            )
        self.db.commit()

    # ---------- facts ----------

    def get_facts(self):
        rows = self.db.execute("SELECT key, value FROM facts ORDER BY key")
        return {row["key"]: row["value"] for row in rows}

    def set_fact(self, key, value):
        key = key.strip().lower().replace(" ", "_")
        if not key or not value.strip():
            return
        self.db.execute(
            "INSERT INTO facts (key, value, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            (key, value.strip(), now()),
        )
        self.db.commit()

    def forget_fact(self, key):
        key = key.strip().lower().replace(" ", "_")
        if key == "assistant_name":
            return  # never lose the assistant's name
        self.db.execute("DELETE FROM facts WHERE key = ?", (key,))
        self.db.commit()

    # ---------- projects ----------

    def list_projects(self):
        return self.db.execute(
            "SELECT * FROM projects ORDER BY updated_at DESC"
        ).fetchall()

    def get_project(self, name):
        return self.db.execute(
            "SELECT * FROM projects WHERE name = ?", (name.strip(),)
        ).fetchone()

    def get_project_by_id(self, project_id):
        return self.db.execute(
            "SELECT * FROM projects WHERE id = ?", (project_id,)
        ).fetchone()

    def create_project(self, name, description=""):
        self.db.execute(
            "INSERT OR IGNORE INTO projects (name, description, created_at, updated_at) "
            "VALUES (?, ?, ?, ?)",
            (name.strip(), description.strip(), now(), now()),
        )
        self.db.commit()
        return self.get_project(name)

    def touch_project(self, project_id):
        self.db.execute(
            "UPDATE projects SET updated_at = ? WHERE id = ?", (now(), project_id)
        )
        self.db.commit()

    # ---------- messages ----------

    def add_message(self, project_id, role, content):
        self.db.execute(
            "INSERT INTO messages (project_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (project_id, role, content, now()),
        )
        self.db.commit()
        self.touch_project(project_id)

    def recent_messages(self, project_id, limit=20):
        rows = self.db.execute(
            "SELECT role, content FROM messages WHERE project_id = ? ORDER BY id DESC LIMIT ?",
            (project_id, limit),
        ).fetchall()
        return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

    # ---------- list items ----------

    def open_items(self, project_id):
        return self.db.execute(
            "SELECT id, text FROM items WHERE project_id = ? AND done = 0 ORDER BY id",
            (project_id,),
        ).fetchall()

    def add_item(self, project_id, text):
        text = text.strip()
        if not text:
            return
        existing = [row["text"].lower() for row in self.open_items(project_id)]
        if text.lower() in existing:
            return
        self.db.execute(
            "INSERT INTO items (project_id, text, created_at) VALUES (?, ?, ?)",
            (project_id, text, now()),
        )
        self.db.commit()

    def complete_item(self, project_id, text):
        """Mark the open item that best matches `text` as done. Returns True if found."""
        target = text.strip().lower()
        for row in self.open_items(project_id):
            item = row["text"].lower()
            if target == item or target in item or item in target:
                self.db.execute("UPDATE items SET done = 1 WHERE id = ?", (row["id"],))
                self.db.commit()
                return True
        return False
