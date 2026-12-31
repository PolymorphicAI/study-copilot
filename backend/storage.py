"""Saves decks, bookmarks and study progress in a local SQLite file."""

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path

DB_PATH = Path(
    os.environ.get("STUDY_COPILOT_DB") or Path(__file__).resolve().parent / "study_copilot.db"
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    topic TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    created_at TEXT NOT NULL,
    offline_mode INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS cards (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id),
    position INTEGER NOT NULL,
    data TEXT NOT NULL,      -- the card as JSON
    viewed_at TEXT,          -- first view
    bookmarked_at TEXT
);
CREATE INDEX IF NOT EXISTS cards_by_session ON cards(session_id, position);
CREATE TABLE IF NOT EXISTS quiz_attempts (
    id INTEGER PRIMARY KEY,
    card_id TEXT NOT NULL REFERENCES cards(id),
    correct INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS study_days (
    day TEXT PRIMARY KEY     -- local date, YYYY-MM-DD
);
"""


@contextmanager
def _connect():
    """Open the database, committing on success and rolling back on error."""
    db = sqlite3.connect(DB_PATH)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        with db:
            yield db
    finally:
        db.close()


def _now() -> str:
    return datetime.now().isoformat()


def _today() -> date:
    return date.today()


def init() -> None:
    with _connect() as db:
        db.executescript(SCHEMA)


def save_session(session_id, topic, difficulty, cards, offline_mode) -> None:
    with _connect() as db:
        db.execute(
            "INSERT INTO sessions VALUES (?, ?, ?, ?, ?)",
            (session_id, topic, difficulty, _now(), offline_mode),
        )
        db.executemany(
            "INSERT INTO cards (id, session_id, position, data) VALUES (?, ?, ?, ?)",
            [(c["id"], session_id, i, json.dumps(c)) for i, c in enumerate(cards)],
        )


def get_session(session_id):
    """Return a session with its cards, or None"""
    with _connect() as db:
        session = db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if session is None:
            return None
        cards = db.execute(
            "SELECT data FROM cards WHERE session_id = ? ORDER BY position", (session_id,)
        ).fetchall()
    return {
        "session_id": session["id"],
        "topic": session["topic"],
        "difficulty": session["difficulty"],
        "cards": [json.loads(c["data"]) for c in cards],
        "created_at": session["created_at"],
        "offline_mode": bool(session["offline_mode"]),
    }


def list_sessions():
    """Return session summaries, newest first"""
    with _connect() as db:
        rows = db.execute(
            """SELECT s.*, COUNT(c.id) AS num_cards
               FROM sessions s LEFT JOIN cards c ON c.session_id = s.id
               GROUP BY s.id ORDER BY s.created_at DESC"""
        ).fetchall()
    return [
        {
            "session_id": r["id"],
            "topic": r["topic"],
            "difficulty": r["difficulty"],
            "num_cards": r["num_cards"],
            "created_at": r["created_at"],
            "offline_mode": bool(r["offline_mode"]),
        }
        for r in rows
    ]


def get_card(card_id):
    """Return a card, or None"""
    with _connect() as db:
        row = db.execute("SELECT data FROM cards WHERE id = ?", (card_id,)).fetchone()
    return json.loads(row["data"]) if row else None


def toggle_bookmark(card_id) -> bool:
    """Flip a card's bookmark and return whether it is now bookmarked"""
    with _connect() as db:
        db.execute(
            """UPDATE cards SET bookmarked_at = CASE WHEN bookmarked_at IS NULL THEN ? END
               WHERE id = ?""",
            (_now(), card_id),
        )
        row = db.execute("SELECT bookmarked_at FROM cards WHERE id = ?", (card_id,)).fetchone()
    return row["bookmarked_at"] is not None


def _record_study_day(db) -> None:
    db.execute("INSERT OR IGNORE INTO study_days VALUES (?)", (_today().isoformat(),))


def record_view(card_id) -> None:
    with _connect() as db:
        db.execute(
            "UPDATE cards SET viewed_at = COALESCE(viewed_at, ?) WHERE id = ?", (_now(), card_id)
        )
        _record_study_day(db)


def record_answer(card_id, correct: bool) -> None:
    with _connect() as db:
        db.execute(
            "INSERT INTO quiz_attempts (card_id, correct, created_at) VALUES (?, ?, ?)",
            (card_id, correct, _now()),
        )
        _record_study_day(db)


def _streak(days) -> int:
    """Count consecutive study days. A streak survives until a full day is missed."""
    day = _today()
    if day.isoformat() not in days:
        day -= timedelta(days=1)
    streak = 0
    while day.isoformat() in days:
        streak += 1
        day -= timedelta(days=1)
    return streak


def get_progress():
    with _connect() as db:
        viewed = db.execute("SELECT COUNT(viewed_at) FROM cards").fetchone()[0]
        attempted, correct = db.execute(
            "SELECT COUNT(*), COALESCE(SUM(correct), 0) FROM quiz_attempts"
        ).fetchone()
        days = {r["day"] for r in db.execute("SELECT day FROM study_days")}
        bookmarks = db.execute(
            """SELECT session_id, data FROM cards
               WHERE bookmarked_at IS NOT NULL ORDER BY bookmarked_at"""
        ).fetchall()
    cards = [(r["session_id"], json.loads(r["data"])) for r in bookmarks]
    return {
        "cards_viewed": viewed,
        "quizzes_attempted": attempted,
        "quizzes_correct": correct,
        "accuracy": round(correct / attempted * 100, 1) if attempted else 0,
        "study_streak": _streak(days),
        "bookmarks": [
            {"id": c["id"], "title": c["title"], "type": c["type"], "session_id": session_id}
            for session_id, c in cards
        ],
    }
