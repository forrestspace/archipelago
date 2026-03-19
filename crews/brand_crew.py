"""
Brand crew: takes a brand brief, produces a DTCG token set.

Flow:
1. Brand Guru generates the full token set
2. Token Mapper validates the structure
3. Output written to schema/brands/{brand_name}.json
"""

import json
from pathlib import Path
from crewai import Crew, Task, Process
from agents.brand_guru import BrandGuruAgent
from agents.token_mapper import TokenMapperAgent

OUTPUT_DIR = Path(__file__).parent.parent / "output" / "brands"


def build_brand_crew(brand_name: str, personality: str, industry: str) -> Crew:
    guru = BrandGuruAgent().agent
    token_mapper = TokenMapperAgent().agent

    task_generate_tokens = Task(
        description=f"""
        Generate a complete DTCG token set for this brand:

        Brand name: {brand_name}
        Personality: {personality}
        Industry: {industry}

        Produce a complete JSON token set in DTCG format covering:
        - Color: primary, secondary, neutral scale (50-950), semantic (success, warning, error, info)
        - Typography: font families, size scale, line heights, weights
        - Spacing: scale (4px base)
        - Border radius: scale
        - Shadow: elevation scale

        All tokens must follow the brand layer convention:
        - Reference global tokens by path, don't hardcode values at the brand layer
        - Use $value with {curly.brace.references} for token references
        - Follow W3C DTCG format ($value, $type, $description)

        Output ONLY valid JSON.
        """,
        expected_output="Complete DTCG token set as valid JSON",
        agent=guru,
    )

    task_validate = Task(
        description=f"""
        Validate this DTCG token set for {brand_name}:

        Check:
        - Valid DTCG format ($value, $type on all tokens)
        - No hardcoded primitives at the brand layer (should be references)
        - Complete coverage: color, typography, spacing, radius, shadow
        - Semantic color tokens present for all states
        - Token naming is consistent and follows convention

        If issues found, provide the corrected JSON.
        If valid, confirm and return the token set unchanged.
        """,
        expected_output="Validated DTCG token JSON — corrected if needed, confirmed if valid",
        agent=token_mapper,
        context=[task_generate_tokens],
    )

    return Crew(
        agents=[guru, token_mapper],
        tasks=[task_generate_tokens, task_validate],
        process=Process.sequential,
        verbose=True,
    )


def save_brand_output(brand_name: str, token_json: str):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_file = OUTPUT_DIR / f"{brand_name.lower().replace(' ', '-')}.json"

    try:
        parsed = json.loads(token_json)
        output_file.write_text(json.dumps(parsed, indent=2))
        return output_file
    except json.JSONDecodeError:
        # Save raw if parse fails — let human sort it
        raw_file = OUTPUT_DIR / f"{brand_name.lower().replace(' ', '-')}_raw.txt"
        raw_file.write_text(token_json)
        return raw_file
