"""
Observability — token usage, cost, and task diagnostics.

Answers the harness article's diagnostic questions:
- Which tasks consistently burn the most context?
- Where are agents getting stuck?
- What's the cost per component / per brand run?
- Which agents have the lowest confidence scores?

Data feeds into the monitor dashboard and the Librarian review.
"""

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "logs" / "memory.db"

# Anthropic pricing (per million tokens) — update as pricing changes
PRICING = {
    "claude-sonnet-4-20250514": {
        "input": 3.00,
        "output": 15.00,
    },
    "claude-opus-4-20250514": {
        "input": 15.00,
        "output": 75.00,
    },
}


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_observability_tables():
    """Add observability tables to the existing DB."""
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS token_usage (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            agent_name TEXT NOT NULL,
            task_type TEXT NOT NULL,
            task_log_id INTEGER,
            input_tokens INTEGER NOT NULL,
            output_tokens INTEGER NOT NULL,
            model TEXT NOT NULL,
            estimated_cost_usd REAL
        );

        CREATE TABLE IF NOT EXISTS task_timing (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_log_id INTEGER NOT NULL,
            agent_name TEXT NOT NULL,
            started_at TEXT NOT NULL,
            completed_at TEXT,
            duration_seconds REAL
        );
    """)
    conn.commit()
    conn.close()


def record_token_usage(
    agent_name: str,
    task_type: str,
    input_tokens: int,
    output_tokens: int,
    model: str,
    task_log_id: int | None = None,
):
    """Record token usage for a completed agent task."""
    pricing = PRICING.get(model, {"input": 3.00, "output": 15.00})
    cost = (input_tokens / 1_000_000 * pricing["input"]) + \
           (output_tokens / 1_000_000 * pricing["output"])

    conn = get_connection()
    conn.execute(
        """INSERT INTO token_usage
           (created_at, agent_name, task_type, task_log_id, input_tokens, output_tokens, model, estimated_cost_usd)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (datetime.utcnow().isoformat(), agent_name, task_type, task_log_id,
         input_tokens, output_tokens, model, round(cost, 6)),
    )
    conn.commit()
    conn.close()


def start_task_timer(task_log_id: int, agent_name: str) -> int:
    """Start timing a task. Returns timing ID."""
    conn = get_connection()
    cursor = conn.execute(
        "INSERT INTO task_timing (task_log_id, agent_name, started_at) VALUES (?, ?, ?)",
        (task_log_id, agent_name, datetime.utcnow().isoformat()),
    )
    conn.commit()
    timing_id = cursor.lastrowid
    conn.close()
    return timing_id


def stop_task_timer(timing_id: int):
    """Stop timing a task."""
    now = datetime.utcnow()
    conn = get_connection()
    row = conn.execute(
        "SELECT started_at FROM task_timing WHERE id = ?", (timing_id,)
    ).fetchone()

    if row:
        started = datetime.fromisoformat(row["started_at"])
        duration = (now - started).total_seconds()
        conn.execute(
            "UPDATE task_timing SET completed_at = ?, duration_seconds = ? WHERE id = ?",
            (now.isoformat(), duration, timing_id),
        )
        conn.commit()
    conn.close()


def get_cost_report(days: int = 30) -> dict:
    """Total cost breakdown by agent over the last N days."""
    since = (datetime.utcnow() - timedelta(days=days)).isoformat()
    conn = get_connection()

    rows = conn.execute(
        """SELECT agent_name,
                  COUNT(*) as task_count,
                  SUM(input_tokens) as total_input,
                  SUM(output_tokens) as total_output,
                  SUM(estimated_cost_usd) as total_cost
           FROM token_usage
           WHERE created_at > ?
           GROUP BY agent_name
           ORDER BY total_cost DESC""",
        (since,),
    ).fetchall()
    conn.close()

    total_cost = sum(r["total_cost"] or 0 for r in rows)

    return {
        "period_days": days,
        "total_cost_usd": round(total_cost, 4),
        "by_agent": [
            {
                "agent": r["agent_name"],
                "tasks": r["task_count"],
                "input_tokens": r["total_input"],
                "output_tokens": r["total_output"],
                "cost_usd": round(r["total_cost"] or 0, 4),
            }
            for r in rows
        ],
    }


def get_slow_tasks(threshold_seconds: float = 60.0) -> list[dict]:
    """Find tasks that consistently take longer than threshold."""
    conn = get_connection()
    rows = conn.execute(
        """SELECT agent_name, task_log_id, duration_seconds, started_at
           FROM task_timing
           WHERE duration_seconds > ? AND completed_at IS NOT NULL
           ORDER BY duration_seconds DESC
           LIMIT 20""",
        (threshold_seconds,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_low_confidence_agents(threshold: int = 5) -> list[dict]:
    """Find agents with consistently low confidence scores — harness diagnostic signal."""
    conn = get_connection()
    rows = conn.execute(
        """SELECT agent_name,
                  AVG(confidence) as avg_confidence,
                  COUNT(*) as task_count,
                  COUNT(CASE WHEN confidence <= ? THEN 1 END) as low_confidence_count
           FROM task_logs
           GROUP BY agent_name
           HAVING low_confidence_count > 2
           ORDER BY avg_confidence ASC""",
        (threshold,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_harness_diagnostic() -> dict:
    """
    Full harness diagnostic — surfaces where the environment needs work.
    This is the 'environment audit' the article describes.
    """
    cost = get_cost_report(days=7)
    slow = get_slow_tasks(threshold_seconds=120)
    low_conf = get_low_confidence_agents(threshold=5)

    conn = get_connection()

    # Agents with high revision/rejection rates
    outcome_rows = conn.execute(
        """SELECT agent_name,
                  COUNT(*) as total,
                  COUNT(CASE WHEN outcome = 'approved' THEN 1 END) as approved,
                  COUNT(CASE WHEN outcome = 'revised' THEN 1 END) as revised,
                  COUNT(CASE WHEN outcome = 'rejected' THEN 1 END) as rejected
           FROM task_logs
           WHERE outcome IS NOT NULL
           GROUP BY agent_name"""
    ).fetchall()
    conn.close()

    problem_agents = []
    for r in outcome_rows:
        total = r["total"]
        if total > 0:
            revision_rate = (r["revised"] + r["rejected"]) / total
            if revision_rate > 0.3:  # 30% revision rate is a signal
                problem_agents.append({
                    "agent": r["agent_name"],
                    "revision_rate": round(revision_rate, 2),
                    "total_tasks": total,
                })

    return {
        "generated_at": datetime.utcnow().isoformat(),
        "cost_last_7_days": cost["total_cost_usd"],
        "slow_tasks": slow[:5],
        "low_confidence_agents": low_conf,
        "high_revision_rate_agents": problem_agents,
        "recommendation": _generate_recommendation(problem_agents, low_conf, slow),
    }


def _generate_recommendation(problem_agents, low_conf, slow_tasks) -> list[str]:
    recs = []

    for agent in problem_agents:
        recs.append(
            f"{agent['agent']} has a {int(agent['revision_rate']*100)}% revision rate — "
            f"review its system prompt and recent human feedback in the Librarian"
        )

    for agent in low_conf:
        recs.append(
            f"{agent['agent_name']} averages {round(agent['avg_confidence'], 1)}/10 confidence — "
            f"it may need more context or clearer task scoping from the Navigator"
        )

    if slow_tasks:
        recs.append(
            f"{len(slow_tasks)} tasks exceeded 2 minutes — "
            f"consider breaking these task types into smaller units"
        )

    if not recs:
        recs.append("No significant harness issues detected in recent runs.")

    return recs
