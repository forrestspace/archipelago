"""
Worktree Manager — git worktree isolation for parallel agent tasks.

Every agent task gets its own worktree.
Changes are validated in isolation before merging to main.
Prevents parallel agents stepping on each other.

Based on the pattern described in the harness article:
"One agent, one worktree."
"""

import subprocess
import uuid
from pathlib import Path
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime

PROJECT_ROOT = Path.cwd()
WORKTREES_DIR = PROJECT_ROOT / ".worktrees"


@dataclass
class Worktree:
    id: str
    branch: str
    path: Path
    task_description: str
    created_at: str


def create_worktree(task_description: str, base_branch: str = "main") -> Worktree:
    """
    Create an isolated git worktree for a task.
    Returns a Worktree object with path and branch info.
    """
    WORKTREES_DIR.mkdir(exist_ok=True)

    task_id = str(uuid.uuid4())[:8]
    branch_name = f"agent/{task_id}"
    worktree_path = WORKTREES_DIR / task_id

    # Create branch from base
    subprocess.run(
        ["git", "checkout", "-b", branch_name, base_branch],
        check=True,
        capture_output=True,
    )

    # Add worktree
    subprocess.run(
        ["git", "worktree", "add", str(worktree_path), branch_name],
        check=True,
        capture_output=True,
    )

    return Worktree(
        id=task_id,
        branch=branch_name,
        path=worktree_path,
        task_description=task_description,
        created_at=datetime.utcnow().isoformat(),
    )


def remove_worktree(worktree: Worktree, merged: bool = False):
    """
    Clean up a worktree after task completion.
    If merged=True, deletes the branch. Otherwise keeps it for review.
    """
    subprocess.run(
        ["git", "worktree", "remove", str(worktree.path), "--force"],
        capture_output=True,
    )

    if merged:
        subprocess.run(
            ["git", "branch", "-D", worktree.branch],
            capture_output=True,
        )


def merge_worktree(worktree: Worktree, commit_message: str) -> bool:
    """
    Attempt to merge a worktree branch into main.
    Returns True if successful, False if conflicts.
    """
    # Get back to main
    subprocess.run(["git", "checkout", "main"], check=True, capture_output=True)

    result = subprocess.run(
        ["git", "merge", "--no-ff", worktree.branch, "-m", commit_message],
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        # Merge conflict — abort and return False
        subprocess.run(["git", "merge", "--abort"], capture_output=True)
        return False

    return True


def list_active_worktrees() -> list[dict]:
    """List all active agent worktrees."""
    result = subprocess.run(
        ["git", "worktree", "list", "--porcelain"],
        capture_output=True,
        text=True,
    )

    worktrees = []
    current = {}
    for line in result.stdout.strip().split("\n"):
        if line.startswith("worktree "):
            if current:
                worktrees.append(current)
            current = {"path": line.split(" ", 1)[1]}
        elif line.startswith("branch "):
            current["branch"] = line.split(" ", 1)[1]
        elif line.startswith("HEAD "):
            current["head"] = line.split(" ", 1)[1]

    if current:
        worktrees.append(current)

    # Filter to agent worktrees only
    return [w for w in worktrees if "agent/" in w.get("branch", "")]


@contextmanager
def isolated_task(task_description: str, base_branch: str = "main"):
    """
    Context manager for isolated agent task execution.

    Usage:
        with isolated_task("Build arch-badge component") as worktree:
            # Agent runs here, in worktree.path
            # On success: branch is ready for merge review
            # On exception: worktree is cleaned up
    """
    worktree = create_worktree(task_description, base_branch)
    try:
        yield worktree
    except Exception:
        remove_worktree(worktree, merged=False)
        raise


def worktree_status_report() -> str:
    """Human-readable status of all active worktrees."""
    active = list_active_worktrees()
    if not active:
        return "No active agent worktrees."

    lines = [f"Active worktrees ({len(active)}):"]
    for w in active:
        lines.append(f"  {w.get('branch', 'unknown')} → {w.get('path', '')}")
    return "\n".join(lines)
