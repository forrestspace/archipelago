"""
Initializer: runs once at project start.
Sets up the environment scaffold that all future crew sessions depend on.

Distinct from the Navigator — Navigator routes tasks.
Initializer bootstraps the project so tasks can run reliably at all.

Produces:
- init.sh          — reliable environment startup script
- feature_list.json — ground truth for what's built and what isn't
- claude-progress.txt — session handoff log
- Initial git commit
"""

import json
import os
import subprocess
from datetime import datetime
from pathlib import Path
from anthropic import Anthropic
from rich.console import Console
from rich.panel import Panel

console = Console()
client = Anthropic()

PROJECT_ROOT = Path.cwd()
PROMPTS_DIR = Path(__file__).parent / "prompts"


def run_initializer(
    project_name: str,
    description: str,
    component_list: list[str],
    tech_stack: dict,
):
    """
    Bootstrap a new Archipelago project.
    Call this once before running any crew tasks.
    """
    console.rule("[bold cyan]Archipelago Initializer")
    console.print(f"Bootstrapping: [bold]{project_name}[/bold]\n")

    _check_git()
    feature_list = _generate_feature_list(project_name, description, component_list, tech_stack)
    _write_feature_list(feature_list)
    _write_progress_file(project_name)
    _write_init_sh(tech_stack)
    _write_agents_md(project_name, description, tech_stack)
    _initial_commit(project_name)

    console.print(Panel(
        "[green]✓[/green] feature_list.json\n"
        "[green]✓[/green] claude-progress.txt\n"
        "[green]✓[/green] init.sh\n"
        "[green]✓[/green] AGENTS.md\n"
        "[green]✓[/green] Initial git commit",
        title="Initializer Complete",
        border_style="green",
    ))
    console.print("\nRun [bold]uv run python main.py navigate[/bold] to start your first task.")


def _check_git():
    """Ensure we're in a git repo."""
    result = subprocess.run(["git", "rev-parse", "--git-dir"], capture_output=True)
    if result.returncode != 0:
        subprocess.run(["git", "init"], check=True)
        subprocess.run(["git", "commit", "--allow-empty", "-m", "init"], check=True)
        console.print("[dim]Initialized git repo[/dim]")


def _generate_feature_list(
    project_name: str,
    description: str,
    component_list: list[str],
    tech_stack: dict,
) -> list[dict]:
    """Use Claude to generate a comprehensive feature list from the project brief."""
    console.print("Generating feature list...")

    response = client.messages.create(
        model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514"),
        max_tokens=4000,
        system="""You generate comprehensive, verifiable feature lists for design system projects.

Each feature must be:
- A specific, end-to-end verifiable behavior
- Testable by a browser automation agent (Playwright)
- Scoped to a single component or token concern

Respond ONLY with a JSON array. Each item:
{
  "id": "unique-kebab-case-id",
  "category": "component | token | brand | documentation | accessibility | security",
  "component": "component name or null",
  "description": "one sentence description",
  "steps": ["step 1", "step 2", "step 3"],
  "passes": false
}

No preamble, no markdown, just the JSON array.""",
        messages=[{
            "role": "user",
            "content": f"""Project: {project_name}
Description: {description}
Components to build: {json.dumps(component_list)}
Tech stack: {json.dumps(tech_stack)}

Generate a complete feature list covering every component, token set, brand, accessibility requirement, and security check."""
        }]
    )

    try:
        raw = response.content[0].text
        start = raw.find("[")
        end = raw.rfind("]") + 1
        return json.loads(raw[start:end])
    except (json.JSONDecodeError, ValueError):
        console.print("[yellow]Warning: Could not parse feature list — using minimal default[/yellow]")
        return _default_feature_list(component_list)


def _default_feature_list(component_list: list[str]) -> list[dict]:
    return [
        {
            "id": f"{comp.lower().replace(' ', '-')}-renders",
            "category": "component",
            "component": comp,
            "description": f"{comp} renders without errors",
            "steps": [
                f"Import {comp} component",
                "Mount in test environment",
                "Verify no console errors",
                "Verify expected DOM structure",
            ],
            "passes": False,
        }
        for comp in component_list
    ]


def _write_feature_list(features: list[dict]):
    path = PROJECT_ROOT / "feature_list.json"
    path.write_text(json.dumps(features, indent=2))
    console.print(f"[dim]Wrote {len(features)} features to feature_list.json[/dim]")


def _write_progress_file(project_name: str):
    path = PROJECT_ROOT / "claude-progress.txt"
    content = f"""# {project_name} — Agent Progress Log

## Project initialized: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}

### How to use this file
- Read this at the START of every session to orient yourself
- Write to this at the END of every session before committing
- Be specific: what you did, what state you left things in, what's next

### Session log

---
[{datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}] INITIALIZER
- Project scaffolded
- feature_list.json generated with all features marked passes: false
- init.sh created for environment startup
- AGENTS.md created with project overview
- Status: Ready for first task
- Next: Run Navigator with first component brief
---
"""
    path.write_text(content)


def _write_init_sh(tech_stack: dict):
    """Generate an init.sh based on the tech stack."""
    path = PROJECT_ROOT / "init.sh"

    lines = ["#!/bin/bash", "# Generated by Archipelago Initializer", "# Run this at the start of every agent session", "set -e", ""]

    package_manager = tech_stack.get("package_manager", "npm")
    has_storybook = tech_stack.get("storybook", True)
    has_playwright = tech_stack.get("playwright", True)

    lines += [
        "echo '→ Installing dependencies'",
        f"{package_manager} install",
        "",
        "echo '→ Building tokens'",
        f"{package_manager} run build:tokens 2>/dev/null || echo 'No token build step found'",
        "",
    ]

    if has_storybook:
        lines += [
            "echo '→ Starting Storybook (background)'",
            f"{package_manager} run storybook &",
            "sleep 3",
            "",
        ]

    if has_playwright:
        lines += [
            "echo '→ Installing Playwright browsers'",
            f"{package_manager} run playwright install --with-deps 2>/dev/null || npx playwright install --with-deps",
            "",
        ]

    lines += [
        "echo '✓ Environment ready'",
    ]

    path.write_text("\n".join(lines))
    path.chmod(0o755)


def _write_agents_md(project_name: str, description: str, tech_stack: dict):
    """Write the AGENTS.md entry point."""
    path = PROJECT_ROOT / "AGENTS.md"
    content = f"""# {project_name} — Agent Entry Point

{description}

## Quick orientation (read in this order)
1. `claude-progress.txt` — what was done last session
2. `feature_list.json` — ground truth for what's built (passes: true/false)
3. `git log --oneline -20` — recent commits

## Environment startup
```bash
./init.sh
```

## Tech stack
{json.dumps(tech_stack, indent=2)}

## Rules
- Complete one feature at a time — verify it passes before moving to the next
- Update `feature_list.json` passes field only after end-to-end verification
- Commit after every completed feature with a descriptive message
- Update `claude-progress.txt` before ending every session
- Never mark a feature as passing based on unit tests alone — verify in browser

## Deeper docs
- `docs/architecture.md` — system architecture (create when relevant)
- `docs/tokens.md` — token schema and conventions
- `docs/components.md` — component API conventions

## Crew available
Navigator → routes your brief to the right crew
Architect → orchestrates complex tasks
Component Builder → writes Lit components
Token Mapper → audits token usage
A11y Auditor → WCAG compliance
Red Team → security audit
Brand Guru → generates DTCG token sets
Librarian → runs learning reviews (scheduled, not per task)
"""
    path.write_text(content)


def _initial_commit(project_name: str):
    subprocess.run(["git", "add", "feature_list.json", "claude-progress.txt", "init.sh", "AGENTS.md"], check=True)
    subprocess.run([
        "git", "commit", "-m",
        f"chore: initialize {project_name} harness scaffold\n\nGenerated by Archipelago Initializer\n- feature_list.json with all features\n- claude-progress.txt\n- init.sh\n- AGENTS.md"
    ], check=True)
    console.print("[dim]Initial commit created[/dim]")
