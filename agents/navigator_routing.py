"""
Navigator: pre-flight agent that decides crew composition before any task runs.

Every brief goes through here first. The Navigator reads it, assesses complexity,
and returns a crew plan. The crew plan then drives which crew gets assembled.
"""

import json
import os
from anthropic import Anthropic
from pathlib import Path
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from memory.db import log_task

console = Console()
client = Anthropic()

PROMPTS_DIR = Path(__file__).parent / "prompts"


def navigate(brief: str, brief_type: str = "component") -> dict:
    """
    Run the Navigator on a brief.
    Returns a crew plan dict.
    Logs the decision to the OODA memory layer.
    """
    console.rule("[bold cyan]Navigator")
    console.print(f"Reading brief: [italic]{brief[:80]}...[/italic]\n" if len(brief) > 80 else f"Reading brief: [italic]{brief}[/italic]\n")

    prompt = _load_prompt()

    response = client.messages.create(
        model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514"),
        max_tokens=1000,
        system=prompt,
        messages=[
            {
                "role": "user",
                "content": f"Brief type: {brief_type}\n\nBrief: {brief}",
            }
        ],
    )

    raw = response.content[0].text

    # Split JSON from decision log
    crew_plan = _parse_crew_plan(raw)
    decision_log = _parse_decision_log(raw)

    # Log to OODA memory
    log_task(
        agent_name="navigator",
        task_type=f"route_{brief_type}",
        task_input=brief,
        approach=decision_log.get("approach", ""),
        output_summary=json.dumps(crew_plan),
        confidence=int(decision_log.get("confidence", 7)),
        flags=decision_log.get("flags", []),
    )

    _display_crew_plan(crew_plan)

    return crew_plan


def _parse_crew_plan(raw: str) -> dict:
    """Extract JSON crew plan from Navigator response."""
    try:
        # Find JSON block
        start = raw.find("{")
        end = raw.rfind("}") + 1
        if start >= 0 and end > start:
            return json.loads(raw[start:end])
    except json.JSONDecodeError:
        pass

    # Fallback — return a safe full crew plan
    return {
        "complexity": "complex",
        "brief_summary": "Could not parse Navigator output — running full crew",
        "risks": ["Navigator parsing failed — review output manually"],
        "agents": ["architect", "component_builder", "token_mapper", "a11y_auditor", "red_team"],
        "context": {},
        "skip_reason": {},
        "escalate_to_human": False,
        "escalation_reason": None,
    }


def _parse_decision_log(raw: str) -> dict:
    """Extract decision log fields from Navigator response."""
    log = {"approach": "", "confidence": 7, "flags": []}

    if "DECISION LOG:" not in raw:
        return log

    log_section = raw.split("DECISION LOG:")[1]

    for line in log_section.strip().split("\n"):
        line = line.strip().lstrip("- ")
        if line.startswith("approach:"):
            log["approach"] = line.replace("approach:", "").strip()
        elif line.startswith("confidence:"):
            try:
                log["confidence"] = int(line.replace("confidence:", "").strip())
            except ValueError:
                pass
        elif line.startswith("flags:"):
            flags_raw = line.replace("flags:", "").strip()
            if flags_raw and flags_raw.lower() != "none":
                log["flags"] = [f.strip() for f in flags_raw.split(",")]

    return log


def _display_crew_plan(plan: dict):
    """Render the crew plan to terminal."""
    complexity_color = {
        "simple": "green",
        "moderate": "yellow",
        "complex": "red",
    }.get(plan.get("complexity", "complex"), "white")

    console.print(Panel(
        f"[bold]{plan.get('brief_summary', '')}[/bold]\n"
        f"Complexity: [{complexity_color}]{plan.get('complexity', '').upper()}[/{complexity_color}]",
        title="Navigator Decision",
        border_style="cyan",
    ))

    if plan.get("escalate_to_human"):
        console.print(f"\n[bold red]⚠ ESCALATE TO HUMAN:[/bold red] {plan.get('escalation_reason')}")
        return

    table = Table(show_header=True, header_style="bold")
    table.add_column("Agent", width=20)
    table.add_column("Status", width=10)
    table.add_column("Notes", width=40)

    all_agents = [
        "architect", "component_builder", "react_wrapper", "token_mapper",
        "a11y_auditor", "red_team", "storybook_author", "test_writer",
        "brand_guru",
    ]

    for agent in all_agents:
        if agent in plan.get("agents", []):
            context = plan.get("context", {}).get(agent, "")
            table.add_row(agent, "[green]ACTIVE[/green]", context[:40] if context else "")
        else:
            reason = plan.get("skip_reason", {}).get(agent, "not needed")
            table.add_row(agent, "[dim]SKIP[/dim]", f"[dim]{reason}[/dim]")

    console.print(table)

    if plan.get("risks"):
        console.print("\n[yellow]Risks flagged:[/yellow]")
        for risk in plan["risks"]:
            console.print(f"  • {risk}")


def _load_prompt() -> str:
    prompt_file = PROMPTS_DIR / "navigator.md"
    if prompt_file.exists():
        return prompt_file.read_text()
    return ""
