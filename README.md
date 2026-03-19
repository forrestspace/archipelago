# Design System Crew

OODA-loop based multi-agent design system crew with self-learning memory layer.

## Structure

```
design-system-crew/
├── agents/                  # Agent definitions + system prompts
│   ├── prompts/             # Versioned markdown system prompts
│   ├── architect.py
│   ├── component_builder.py
│   ├── react_wrapper.py
│   ├── token_mapper.py
│   ├── a11y_auditor.py
│   ├── storybook_author.py
│   ├── test_writer.py
│   ├── brand_guru.py
│   └── librarian.py
├── crews/                   # Crew definitions (task orchestration)
│   ├── component_crew.py
│   └── brand_crew.py
├── memory/                  # OODA memory layer
│   ├── db.py                # SQLite interface
│   ├── logger.py            # Decision logging
│   └── librarian_review.py  # Pattern extraction + prompt updates
├── schema/                  # Token schema contracts
│   └── dtcg_template.json
├── tools/                   # Shared agent tools
│   ├── file_tools.py
│   └── token_tools.py
├── output/                  # Generated component output
├── logs/                    # Raw decision logs
├── .env.example
├── pyproject.toml
└── main.py
```

## Setup

```bash
# Install uv if you don't have it
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install dependencies
uv sync

# Copy env and add your Anthropic key
cp .env.example .env

# Run a brand brief
uv run python main.py brand --name "Nova" --personality "bold, futuristic, minimal" --industry "fintech"

# Build a component
uv run python main.py component --name "auro-badge" --description "Status indicator with variants"

# Run librarian review (learning loop)
uv run python main.py review
```

## The OODA Loop

Each agent logs structured decisions after every task. The Librarian agent
runs periodically, extracts patterns from logs, and proposes system prompt
updates. You review + approve before they're written.

Observe → Orient → Decide → Act → Log → (Librarian) → Update prompts → repeat
