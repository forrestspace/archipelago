"""
Monitor backend — FastAPI with Server-Sent Events.
Streams real-time agent activity to the dashboard.
"""

import asyncio
import json
import os
from datetime import datetime
from pathlib import Path
from typing import AsyncGenerator

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

load_dotenv()

from memory.db import init_db, get_logs_for_agent, get_proposed_patterns

app = FastAPI(title="Archipelago Crew Monitor")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory event queue — agents push events here, SSE streams them out
event_queue: asyncio.Queue = asyncio.Queue()

AGENTS = [
    {"id": "navigator",         "label": "Navigator",         "role": "Pre-flight routing"},
    {"id": "architect",         "label": "Architect",         "role": "Orchestration"},
    {"id": "component_builder", "label": "Component Builder", "role": "Lit components"},
    {"id": "token_mapper",      "label": "Token Mapper",      "role": "Token audit"},
    {"id": "a11y_auditor",      "label": "A11y Auditor",      "role": "Accessibility"},
    {"id": "red_team",          "label": "Red Team",          "role": "Security"},
    {"id": "storybook_author",  "label": "Storybook",         "role": "Documentation"},
    {"id": "test_writer",       "label": "Test Writer",       "role": "Testing"},
    {"id": "brand_guru",        "label": "Brand Guru",        "role": "Brand tokens"},
    {"id": "librarian",         "label": "Librarian",         "role": "OODA learning"},
]

# Agent graph edges — who hands off to whom
EDGES = [
    {"from": "navigator",         "to": "architect"},
    {"from": "navigator",         "to": "brand_guru"},
    {"from": "architect",         "to": "component_builder"},
    {"from": "component_builder", "to": "token_mapper"},
    {"from": "component_builder", "to": "a11y_auditor"},
    {"from": "component_builder", "to": "red_team"},
    {"from": "component_builder", "to": "storybook_author"},
    {"from": "component_builder", "to": "test_writer"},
    {"from": "token_mapper",      "to": "architect"},
    {"from": "a11y_auditor",      "to": "architect"},
    {"from": "red_team",          "to": "architect"},
    {"from": "brand_guru",        "to": "token_mapper"},
    {"from": "architect",         "to": "librarian"},
]


@app.on_event("startup")
async def startup():
    init_db()


@app.get("/api/agents")
def get_agents():
    return {"agents": AGENTS, "edges": EDGES}


@app.get("/api/logs/{agent_name}")
def get_agent_logs(agent_name: str, limit: int = 20):
    logs = get_logs_for_agent(agent_name, limit)
    return {"logs": logs}


@app.get("/api/patterns")
def get_patterns():
    patterns = get_proposed_patterns()
    return {"patterns": patterns}


@app.get("/api/stats")
def get_stats():
    """Aggregate stats across all agents."""
    all_logs = []
    for agent in AGENTS:
        logs = get_logs_for_agent(agent["id"], limit=100)
        all_logs.extend(logs)

    total = len(all_logs)
    approved = len([l for l in all_logs if l.get("outcome") == "approved"])
    revised = len([l for l in all_logs if l.get("outcome") == "revised"])
    rejected = len([l for l in all_logs if l.get("outcome") == "rejected"])
    pending = len([l for l in all_logs if not l.get("outcome")])

    avg_confidence = (
        sum(l.get("confidence", 7) for l in all_logs) / total if total else 0
    )

    return {
        "total_tasks": total,
        "approved": approved,
        "revised": revised,
        "rejected": rejected,
        "pending": pending,
        "avg_confidence": round(avg_confidence, 1),
    }


@app.get("/api/observability/costs")
def get_costs(days: int = 7):
    """Cost breakdown by agent."""
    try:
        from harness.observability import get_cost_report
        return get_cost_report(days=days)
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/observability/diagnostic")
def get_diagnostic():
    """Full harness diagnostic — where the environment needs work."""
    try:
        from harness.observability import get_harness_diagnostic
        return get_harness_diagnostic()
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/features")
def get_features():
    """Feature list status from feature_list.json."""
    try:
        from harness.browser_feedback import get_feature_status
        return get_feature_status()
    except Exception as e:
        return {"error": str(e)}


async def event_generator() -> AsyncGenerator[str, None]:
    """Stream events to the dashboard via SSE."""
    # Send initial heartbeat
    yield f"data: {json.dumps({'type': 'connected', 'timestamp': datetime.utcnow().isoformat()})}\n\n"

    while True:
        try:
            # Wait for events with timeout for keepalive
            event = await asyncio.wait_for(event_queue.get(), timeout=15.0)
            yield f"data: {json.dumps(event)}\n\n"
        except asyncio.TimeoutError:
            # Keepalive ping
            yield f"data: {json.dumps({'type': 'ping', 'timestamp': datetime.utcnow().isoformat()})}\n\n"


@app.get("/api/stream")
async def stream_events():
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


def push_event(event_type: str, agent_name: str, message: str, data: dict = None):
    """
    Call this from anywhere in the crew to push a live event to the dashboard.
    
    Usage:
        from monitor.server import push_event
        push_event("task_start", "component_builder", "Building auro-badge")
        push_event("task_complete", "component_builder", "auro-badge complete", {"confidence": 8})
        push_event("task_error", "red_team", "XSS vulnerability found", {"severity": "critical"})
    """
    event = {
        "type": event_type,
        "agent": agent_name,
        "message": message,
        "timestamp": datetime.utcnow().isoformat(),
        **(data or {}),
    }
    try:
        event_queue.put_nowait(event)
    except asyncio.QueueFull:
        pass  # Drop event if queue is full — don't block the crew


# Serve the dashboard static files
DASHBOARD_DIR = Path(__file__).parent / "dashboard" / "dist"
if DASHBOARD_DIR.exists():
    app.mount("/", StaticFiles(directory=DASHBOARD_DIR, html=True), name="dashboard")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)
