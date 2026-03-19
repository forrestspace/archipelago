"""
Base agent class. Every agent inherits this.
Handles: system prompt loading, task execution, OODA decision logging.
"""

import os
from pathlib import Path
from crewai import Agent, LLM
from memory.db import log_task

PROMPTS_DIR = Path(__file__).parent / "prompts"


class BaseDesignAgent:
    """
    Wraps CrewAI Agent with:
    - Versioned system prompt loading from markdown files
    - Automatic OODA decision logging after every task
    """

    name: str = ""
    role: str = ""
    goal: str = ""
    backstory: str = ""

    def __init__(self):
        prompt = self._load_prompt()
        full_backstory = f"{self.backstory}\n\n{prompt}" if prompt else self.backstory

        self._llm = LLM(
            model=f"anthropic/{os.getenv('ANTHROPIC_MODEL', 'claude-sonnet-4-20250514')}",
            api_key=os.getenv("ANTHROPIC_API_KEY"),
        )

        self.agent = Agent(
            role=self.role,
            goal=self.goal,
            backstory=full_backstory,
            llm=self._llm,
            verbose=True,
            allow_delegation=False,
        )

    def _load_prompt(self) -> str:
        """Load the agent's versioned system prompt from markdown."""
        prompt_file = PROMPTS_DIR / f"{self.name}.md"
        if prompt_file.exists():
            return prompt_file.read_text()
        return ""

    def log(
        self,
        task_type: str,
        task_input: str,
        approach: str,
        output_summary: str,
        confidence: int = 7,
        flags: list[str] | None = None,
    ) -> int:
        """
        Log this agent's decision to the OODA memory layer.
        Call this after completing a task.
        Returns log ID for later outcome recording.
        """
        return log_task(
            agent_name=self.name,
            task_type=task_type,
            task_input=task_input,
            approach=approach,
            output_summary=output_summary,
            confidence=confidence,
            flags=flags or [],
        )
