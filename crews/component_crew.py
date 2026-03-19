"""
Component crew: takes a component brief, produces PR-ready output.

Flow:
1. Architect breaks down the brief
2. Component Builder writes the Lit component
3. Token Mapper audits token usage      ─┐ run in parallel (both context=[task_build])
4. A11y Auditor reviews accessibility   ─┘
5. Red Team audits security             ─┘
6. Architect synthesizes into PR-ready output
"""

from crewai import Crew, Task, Process
from agents.architect import ArchitectAgent
from agents.component_builder import ComponentBuilderAgent
from agents.token_mapper import TokenMapperAgent
from agents.a11y_auditor import A11yAuditorAgent
from agents.red_team import RedTeamAgent


def build_component_crew(component_name: str, description: str) -> Crew:
    architect = ArchitectAgent().agent
    builder = ComponentBuilderAgent().agent
    token_mapper = TokenMapperAgent().agent
    a11y = A11yAuditorAgent().agent
    red_team = RedTeamAgent().agent

    task_breakdown = Task(
        description=f"""
        Break down this component brief into a clear spec:
        Component: {component_name}
        Description: {description}

        Produce:
        - Component API (properties, events, slots)
        - Token requirements (what semantic tokens this component needs)
        - Accessibility requirements (ARIA role, keyboard behavior, focus management)
        - Variants and states
        """,
        expected_output="Structured component spec as markdown",
        agent=architect,
    )

    task_build = Task(
        description=f"""
        Build the Lit web component for {component_name} based on the spec from the architect.

        Requirements:
        - Use Lit 3.x patterns
        - All visual properties via CSS custom properties mapped to design tokens
        - No hardcoded color, spacing, or typography values
        - Full TypeScript
        - JSDoc on all public properties

        Also write a structured decision log at the end:
        DECISION LOG:
        - approach: [what you did and why]
        - confidence: [0-10]
        - flags: [list of anything you were uncertain about]
        """,
        expected_output="Complete Lit component TypeScript file + decision log",
        agent=builder,
        context=[task_breakdown],
    )

    task_token_audit = Task(
        description=f"""
        Audit the {component_name} component for correct token usage.

        Check:
        - No hardcoded values
        - All tokens reference the semantic (brand) layer, not globals directly
        - Token naming follows the design system conventions
        - All required states have token coverage (hover, focus, disabled, error)

        Produce a structured audit report.
        """,
        expected_output="Token audit report with pass/fail per check and specific fixes needed",
        agent=token_mapper,
        context=[task_build],
    )

    task_a11y_audit = Task(
        description=f"""
        Audit the {component_name} component for WCAG 2.1 AA compliance.

        Check:
        - Correct ARIA role and attributes
        - Keyboard navigation (Tab, Enter, Space, Arrow keys as applicable)
        - Focus visibility
        - Color contrast (flag token combinations that may fail — token mapper will verify values)
        - Screen reader announcement

        Format findings by severity: Critical | Serious | Moderate | Minor
        Reference specific WCAG success criteria for each finding.
        """,
        expected_output="A11y audit report with severity-ranked findings and WCAG references",
        agent=a11y,
        context=[task_build],
    )

    task_security_audit = Task(
        description=f"""
        Red team the {component_name} component for security vulnerabilities.

        Work through the full attack surface checklist from your system prompt:
        - XSS and injection vectors (innerHTML, unsafeHTML, slots, reflected attributes)
        - CSS injection via custom properties or style attributes
        - Prototype pollution via object properties
        - Shadow DOM exposure beyond intended API
        - Supply chain risks in any dependencies
        - Any fetch/storage usage

        For every finding: severity, location, proof of concept, remediation, OWASP ref.
        If no findings, explicitly state the component passes and summarize what was checked.
        """,
        expected_output="Security audit report with severity-ranked findings, PoCs, and remediations",
        agent=red_team,
        context=[task_build],
    )

    task_synthesize = Task(
        description=f"""
        Synthesize all audit results for {component_name} into a PR-ready summary.

        You have results from: component build, token audit, a11y audit, and security audit.

        Produce:
        1. Final component status: Ready | Needs Revision | Blocked
           - Blocked = any Critical security or a11y finding
           - Needs Revision = any High/Serious findings or token failures
           - Ready = only Minor/Info findings remain
        2. Summary of what was built
        3. Must-fix before merge (Critical/High from any audit)
        4. Follow-up tickets (Medium/Low/Minor findings)
        5. Recommended next steps

        Security findings must be clearly separated from a11y and token findings.
        """,
        expected_output="PR-ready synthesis report as markdown",
        agent=architect,
        context=[task_build, task_token_audit, task_a11y_audit, task_security_audit],
    )

    return Crew(
        agents=[architect, builder, token_mapper, a11y, red_team],
        tasks=[
            task_breakdown,
            task_build,
            task_token_audit,
            task_a11y_audit,
            task_security_audit,  # runs in parallel with a11y and token audits
            task_synthesize,
        ],
        process=Process.sequential,
        verbose=True,
    )
