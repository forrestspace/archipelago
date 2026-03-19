"""
Librarian: the meta-agent that closes the OODA learning loop.

Runs periodically, reads task logs, extracts patterns, proposes system prompt updates.
Nothing gets written to a prompt without human approval.
"""

import json
import os
from pathlib import Path
from anthropic import Anthropic
from rich.console import Console
from rich.table import Table
from rich.prompt import Confirm
from memory.db import (
    get_logs_for_agent,
    get_proposed_patterns,
    save_pattern,
    approve_pattern,
    log_prompt_version,
)

console = Console()
client = Anthropic()

AGENTS = [
    "architect",
    "component_builder",
    "react_wrapper",
    "token_mapper",
    "a11y_auditor",
    "red_team",
    "storybook_author",
    "test_writer",
    "brand_guru",
]

PROMPTS_DIR = Path(__file__).parent.parent / "agents" / "prompts"


def run_librarian_review():
    """Full OODA learning loop review. Run this periodically."""
    console.rule("[bold cyan]Librarian Review")
    console.print("Analyzing task logs for patterns...\n")

    for agent_name in AGENTS:
        logs = get_logs_for_agent(agent_name, limit=50)
        if len(logs) < 3:
            continue

        _analyze_agent_logs(agent_name, logs)

    _present_proposed_patterns()


def _analyze_agent_logs(agent_name: str, logs: list[dict]):
    """Use Claude to extract patterns from an agent's recent logs."""

    # Only look at logs with outcomes recorded
    reviewed_logs = [l for l in logs if l.get("outcome")]
    if len(reviewed_logs) < 3:
        return

    logs_text = json.dumps(reviewed_logs, indent=2)

    response = client.messages.create(
        model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514"),
        max_tokens=1000,
        system="""You are analyzing agent task logs to find learning patterns.
Look for:
- Things the agent consistently gets wrong that humans fix
- Approaches that reliably produce approved outputs
- Flags the agent raises that turn out to be correct/incorrect
- Patterns in human feedback

Respond ONLY with a JSON array of patterns. Each pattern:
{
  "description": "concise description of the pattern",
  "evidence_count": number of log entries supporting this,
  "type": "avoid" | "reinforce",
  "suggested_prompt_addition": "specific language to add to system prompt"
}

If no clear patterns exist, return an empty array [].
No preamble, no markdown, just the JSON array.""",
        messages=[
            {
                "role": "user",
                "content": f"Agent: {agent_name}\n\nLogs:\n{logs_text}",
            }
        ],
    )

    try:
        patterns = json.loads(response.content[0].text)
        min_count = int(os.getenv("LIBRARIAN_MIN_PATTERN_COUNT", "3"))

        for p in patterns:
            if p.get("evidence_count", 0) >= min_count:
                save_pattern(
                    agent_name=agent_name,
                    description=f"[{p['type'].upper()}] {p['description']} | Prompt suggestion: {p['suggested_prompt_addition']}",
                    evidence_count=p["evidence_count"],
                )
                console.print(f"  [green]Pattern found[/green] for {agent_name}: {p['description']}")

    except (json.JSONDecodeError, KeyError):
        console.print(f"  [yellow]Could not parse patterns for {agent_name}[/yellow]")


def _present_proposed_patterns():
    """Show proposed patterns to human for approval."""
    patterns = get_proposed_patterns()
    if not patterns:
        console.print("\n[dim]No new patterns to review.[/dim]")
        return

    console.rule("[bold yellow]Proposed Prompt Updates")
    console.print(f"{len(patterns)} pattern(s) found. Review each:\n")

    table = Table(show_header=True, header_style="bold")
    table.add_column("ID", width=4)
    table.add_column("Agent", width=20)
    table.add_column("Pattern", width=60)
    table.add_column("Evidence", width=8)

    for p in patterns:
        table.add_row(
            str(p["id"]),
            p["agent_name"],
            p["pattern_description"][:60] + "..." if len(p["pattern_description"]) > 60 else p["pattern_description"],
            str(p["evidence_count"]),
        )

    console.print(table)

    for p in patterns:
        console.print(f"\n[bold]Pattern #{p['id']}[/bold] — {p['agent_name']}")
        console.print(p["pattern_description"])

        if Confirm.ask("Apply this to the agent's system prompt?"):
            _apply_pattern_to_prompt(p)
            approve_pattern(p["id"])
            console.print("[green]Applied and approved.[/green]")
        else:
            console.print("[dim]Skipped.[/dim]")


def _apply_pattern_to_prompt(pattern: dict):
    """Append approved pattern to the agent's system prompt file."""
    agent_name = pattern["agent_name"]
    prompt_file = PROMPTS_DIR / f"{agent_name}.md"

    if not prompt_file.exists():
        console.print(f"[red]Prompt file not found: {prompt_file}[/red]")
        return

    current_content = prompt_file.read_text()

    # Get current version number
    version = _get_next_version(agent_name)

    # Back up current version
    backup_file = PROMPTS_DIR / f"{agent_name}_v{version - 1}.md"
    backup_file.write_text(current_content)

    # Append learned rule
    addition = f"\n\n## Learned Rule (v{version})\n{pattern['pattern_description']}\n"
    prompt_file.write_text(current_content + addition)

    log_prompt_version(
        agent_name=agent_name,
        version=version,
        prompt_file=str(prompt_file),
        change_summary=pattern["pattern_description"][:100],
    )

    console.print(f"[dim]Backed up to {backup_file.name}, updated {prompt_file.name}[/dim]")


def _get_next_version(agent_name: str) -> int:
    backups = list(PROMPTS_DIR.glob(f"{agent_name}_v*.md"))
    return len(backups) + 1
