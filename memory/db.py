"""
SQLite memory layer for OODA decision logging.
This is where agents write what they did, why, and what happened.
The Librarian reads this to find patterns and propose prompt updates.
"""

import sqlite3
import json
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "logs" / "memory.db"


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create tables if they don't exist."""
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS task_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            agent_name TEXT NOT NULL,
            task_type TEXT NOT NULL,
            task_input TEXT NOT NULL,
            approach TEXT NOT NULL,
            output_summary TEXT NOT NULL,
            outcome TEXT,                  -- 'approved' | 'revised' | 'rejected'
            human_feedback TEXT,           -- what the human changed or said
            confidence INTEGER,            -- agent self-reported 0-10
            flags TEXT                     -- JSON array of things agent was uncertain about
        );

        CREATE TABLE IF NOT EXISTS patterns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            agent_name TEXT NOT NULL,
            pattern_description TEXT NOT NULL,
            evidence_count INTEGER NOT NULL,
            status TEXT DEFAULT 'proposed', -- 'proposed' | 'approved' | 'rejected'
            approved_at TEXT
        );

        CREATE TABLE IF NOT EXISTS prompt_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            agent_name TEXT NOT NULL,
            version INTEGER NOT NULL,
            prompt_file TEXT NOT NULL,
            change_summary TEXT,
            approved_by TEXT DEFAULT 'human'
        );
    """)
    conn.commit()
    conn.close()


def log_task(
    agent_name: str,
    task_type: str,
    task_input: str,
    approach: str,
    output_summary: str,
    confidence: int = 7,
    flags: list[str] | None = None,
) -> int:
    """Log a completed agent task. Returns the log ID."""
    conn = get_connection()
    cursor = conn.execute(
        """
        INSERT INTO task_logs
            (created_at, agent_name, task_type, task_input, approach, output_summary, confidence, flags)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            datetime.utcnow().isoformat(),
            agent_name,
            task_type,
            task_input,
            approach,
            output_summary,
            confidence,
            json.dumps(flags or []),
        ),
    )
    conn.commit()
    log_id = cursor.lastrowid
    conn.close()
    return log_id


def record_outcome(log_id: int, outcome: str, human_feedback: str | None = None):
    """Record what happened after a human reviewed the agent's output."""
    conn = get_connection()
    conn.execute(
        "UPDATE task_logs SET outcome = ?, human_feedback = ? WHERE id = ?",
        (outcome, human_feedback, log_id),
    )
    conn.commit()
    conn.close()


def get_logs_for_agent(agent_name: str, limit: int = 50) -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM task_logs WHERE agent_name = ? ORDER BY created_at DESC LIMIT ?",
        (agent_name, limit),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_unreviewed_count() -> int:
    conn = get_connection()
    count = conn.execute(
        "SELECT COUNT(*) FROM task_logs WHERE outcome IS NULL"
    ).fetchone()[0]
    conn.close()
    return count


def save_pattern(agent_name: str, description: str, evidence_count: int) -> int:
    conn = get_connection()
    cursor = conn.execute(
        """
        INSERT INTO patterns (created_at, agent_name, pattern_description, evidence_count)
        VALUES (?, ?, ?, ?)
        """,
        (datetime.utcnow().isoformat(), agent_name, description, evidence_count),
    )
    conn.commit()
    pattern_id = cursor.lastrowid
    conn.close()
    return pattern_id


def get_proposed_patterns() -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM patterns WHERE status = 'proposed' ORDER BY evidence_count DESC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def approve_pattern(pattern_id: int):
    conn = get_connection()
    conn.execute(
        "UPDATE patterns SET status = 'approved', approved_at = ? WHERE id = ?",
        (datetime.utcnow().isoformat(), pattern_id),
    )
    conn.commit()
    conn.close()


def log_prompt_version(agent_name: str, version: int, prompt_file: str, change_summary: str):
    conn = get_connection()
    conn.execute(
        """
        INSERT INTO prompt_versions (created_at, agent_name, version, prompt_file, change_summary)
        VALUES (?, ?, ?, ?, ?)
        """,
        (datetime.utcnow().isoformat(), agent_name, version, prompt_file, change_summary),
    )
    conn.commit()
    conn.close()
