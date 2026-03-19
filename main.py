"""
Design System Crew CLI

Usage:
  uv run python main.py component --name "auro-badge" --description "Status indicator"
  uv run python main.py brand --name "Nova" --personality "bold, futuristic" --industry "fintech"
  uv run python main.py review
"""

import typer
from dotenv import load_dotenv
from rich.console import Console
from pathlib import Path

load_dotenv()

from memory.db import init_db

app = typer.Typer(help="Design System Crew CLI")
console = Console()

OUTPUT_DIR = Path("output")


@app.command()
def component(
    name: str = typer.Option(..., help="Component name e.g. auro-badge"),
    description: str = typer.Option(..., help="What the component does"),
):
    """Run the component crew on a new component brief."""
    from crews.component_crew import build_component_crew

    init_db()
    OUTPUT_DIR.mkdir(exist_ok=True)

    console.rule(f"[bold cyan]Building {name}")
    crew = build_component_crew(name, description)
    result = crew.kickoff()

    output_file = OUTPUT_DIR / f"{name}.md"
    output_file.write_text(str(result))

    console.rule("[bold green]Done")
    console.print(f"Output written to {output_file}")
    console.print("\n[dim]Record the outcome with:[/dim]")
    console.print(f"  uv run python main.py outcome --agent component_builder --log-id <id> --outcome approved")


@app.command()
def brand(
    name: str = typer.Option(..., help="Brand name"),
    personality: str = typer.Option(..., help="Personality adjectives e.g. 'bold, futuristic, minimal'"),
    industry: str = typer.Option(..., help="Industry e.g. fintech, healthcare, travel"),
):
    """Run the brand crew to generate a DTCG token set."""
    from crews.brand_crew import build_brand_crew, save_brand_output

    init_db()

    console.rule(f"[bold cyan]Building brand: {name}")
    crew = build_brand_crew(name, personality, industry)
    result = crew.kickoff()

    output_file = save_brand_output(name, str(result))
    console.rule("[bold green]Done")
    console.print(f"Token set written to {output_file}")


@app.command()
def review():
    """Run the Librarian review — extract patterns and propose prompt updates."""
    from memory.librarian_review import run_librarian_review
    init_db()
    run_librarian_review()


@app.command()
def outcome(
    agent: str = typer.Option(..., help="Agent name"),
    log_id: int = typer.Option(..., help="Log ID from task output"),
    result: str = typer.Option(..., help="approved | revised | rejected"),
    feedback: str = typer.Option("", help="What you changed or why"),
):
    """Record what happened after you reviewed an agent's output."""
    from memory.db import record_outcome
    init_db()
    record_outcome(log_id, result, feedback or None)
    console.print(f"[green]Outcome recorded for log {log_id}[/green]")


@app.command()
def init(
    name: str = typer.Option(..., help="Project name e.g. 'Archipelago'"),
    description: str = typer.Option(..., help="One sentence project description"),
    components: str = typer.Option(..., help="Comma-separated component list e.g. 'arch-button,arch-badge,arch-input'"),
    package_manager: str = typer.Option("npm", help="npm | yarn | pnpm"),
):
    """Initialize a new project harness — run this once before anything else."""
    from harness.initializer import run_initializer
    from harness.observability import init_observability_tables
    init_db()
    init_observability_tables()

    component_list = [c.strip() for c in components.split(",")]
    tech_stack = {
        "package_manager": package_manager,
        "components": "Lit 3.x web components",
        "react_wrappers": "@lit/react",
        "tokens": "Style Dictionary 4 + DTCG format",
        "storybook": True,
        "playwright": True,
        "typescript": True,
    }

    run_initializer(name, description, component_list, tech_stack)


@app.command()
def verify(
    component: str = typer.Option(None, help="Component name to verify in browser"),
    features: str = typer.Option(None, help="Comma-separated feature IDs to verify, or 'all'"),
    storybook_url: str = typer.Option("http://localhost:6006", help="Storybook URL"),
):
    """Run browser verification via Playwright against Storybook."""
    init_db()

    if component:
        from harness.browser_feedback import verify_component_sync
        result = verify_component_sync(component, base_url=storybook_url)
        console.print(f"\nComponent: [bold]{result['component']}[/bold]")
        console.print(f"Renders: {'[green]yes[/green]' if result['renders'] else '[red]no[/red]'}")
        console.print(f"Verdict: {'[green]pass[/green]' if result['verdict'] == 'pass' else '[red]fail[/red]'}")
        if result.get("console_errors"):
            console.print(f"[red]Console errors:[/red]")
            for e in result["console_errors"]:
                console.print(f"  {e}")
        if result.get("screenshot_path"):
            console.print(f"[dim]Screenshot: {result['screenshot_path']}[/dim]")

    elif features:
        from harness.browser_feedback import verify_features_sync, get_feature_status
        ids = None if features == "all" else [f.strip() for f in features.split(",")]
        verify_features_sync(feature_ids=ids, base_url=storybook_url)
        status = get_feature_status()
        console.print(f"\n[bold]Feature Status[/bold]")
        console.print(f"Total: {status['total']} | Passing: [green]{status['passing']}[/green] | Failing: [red]{status['failing']}[/red]")
        console.print(f"Completion: [bold]{status['completion_pct']}%[/bold]")

    else:
        from harness.browser_feedback import get_feature_status
        status = get_feature_status()
        if "error" in status:
            console.print(f"[red]{status['error']}[/red]")
        else:
            console.print(f"\n[bold]Feature Status[/bold]")
            console.print(f"Total: {status['total']} | Passing: [green]{status['passing']}[/green] | Failing: [red]{status['failing']}[/red]")
            console.print(f"Completion: [bold]{status['completion_pct']}%[/bold]")
            for cat, counts in status.get("by_category", {}).items():
                console.print(f"  {cat}: {counts['passing']}/{counts['total']}")


@app.command()
def diagnostic():
    """Run harness diagnostic — surfaces where the environment needs work."""
    from harness.observability import get_harness_diagnostic, init_observability_tables
    from rich.table import Table
    init_db()
    init_observability_tables()

    report = get_harness_diagnostic()

    console.rule("[bold cyan]Harness Diagnostic")
    console.print(f"Cost (last 7 days): [bold]${report['cost_last_7_days']}[/bold]")

    if report.get("high_revision_rate_agents"):
        console.print("\n[yellow]High revision rate agents:[/yellow]")
        for a in report["high_revision_rate_agents"]:
            console.print(f"  {a['agent']} — {int(a['revision_rate']*100)}% revision rate")

    if report.get("low_confidence_agents"):
        console.print("\n[yellow]Low confidence agents:[/yellow]")
        for a in report["low_confidence_agents"]:
            console.print(f"  {a['agent_name']} — avg {round(a['avg_confidence'], 1)}/10")

    console.print("\n[bold]Recommendations:[/bold]")
    for rec in report.get("recommendation", []):
        console.print(f"  • {rec}")


@app.command()
def navigate(
    brief: str = typer.Option(..., help="The brief to analyze"),
    brief_type: str = typer.Option("component", help="component | brand | token"),
):
    """Run the Navigator on a brief to see the recommended crew plan before committing."""
    from agents.navigator_routing import navigate as run_navigate
    init_db()
    run_navigate(brief, brief_type)


@app.command()
def monitor():
    """Start the crew monitor dashboard backend."""
    import uvicorn
    console.print("[bold cyan]Starting Archipelago Crew Monitor[/bold cyan]")
    console.print("Dashboard: [link]http://localhost:8000[/link]")
    console.print("API:       [link]http://localhost:8000/api[/link]\n")
    console.print("[dim]Start the frontend separately:[/dim]")
    console.print("[dim]  cd monitor/dashboard && npm install && npm run dev[/dim]\n")
    uvicorn.run(
        "monitor.server:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )


@app.command()
def logs(
    agent: str = typer.Option(..., help="Agent name to query"),
    limit: int = typer.Option(10, help="Number of recent logs"),
):
    """View recent decision logs for an agent."""
    from memory.db import get_logs_for_agent
    from rich.table import Table
    init_db()

    rows = get_logs_for_agent(agent, limit)
    if not rows:
        console.print(f"[dim]No logs found for {agent}[/dim]")
        return

    table = Table(show_header=True, header_style="bold")
    table.add_column("ID", width=4)
    table.add_column("Task", width=20)
    table.add_column("Confidence", width=10)
    table.add_column("Outcome", width=10)
    table.add_column("Date", width=20)

    for r in rows:
        table.add_row(
            str(r["id"]),
            r["task_type"],
            str(r["confidence"]),
            r.get("outcome") or "[dim]pending[/dim]",
            r["created_at"][:16],
        )

    console.print(table)


if __name__ == "__main__":
    app()
