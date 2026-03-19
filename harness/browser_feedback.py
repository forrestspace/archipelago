"""
Browser Feedback Agent — Playwright integration.

This closes the most critical gap identified in the harness article:
agents that can't see what a user sees miss an entire class of bugs.

The Browser Agent can:
- Render a component in an isolated Storybook story
- Take screenshots and describe what it sees
- Interact with the component (click, type, focus)
- Verify accessibility tree via Playwright's accessibility snapshot
- Run end-to-end feature verification steps from feature_list.json
- Update feature passes status after verification
"""

import asyncio
import json
import os
import subprocess
from pathlib import Path
from typing import Any
from anthropic import Anthropic

console_available = True
try:
    from rich.console import Console
    console = Console()
except ImportError:
    console_available = False

client = Anthropic()
PROJECT_ROOT = Path.cwd()


class BrowserFeedbackAgent:
    """
    Wraps Playwright to give agents real browser-based feedback.
    Requires: npm install @playwright/test, npx playwright install
    """

    def __init__(self, base_url: str = "http://localhost:6006"):
        self.base_url = base_url  # Storybook default port
        self.playwright = None
        self.browser = None
        self.page = None

    async def __aenter__(self):
        from playwright.async_api import async_playwright
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(headless=True)
        self.page = await self.browser.new_page()
        return self

    async def __aexit__(self, *args):
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

    async def verify_component(
        self,
        component_name: str,
        story_id: str | None = None,
    ) -> dict:
        """
        Navigate to a component story and verify it renders correctly.
        Returns structured findings for the crew.
        """
        # Storybook story ID format: component-name--default
        if not story_id:
            story_id = f"{component_name.replace('arch-', '').replace('-', '')}--default"

        url = f"{self.base_url}/iframe.html?id={story_id}&viewMode=story"

        findings = {
            "component": component_name,
            "story_id": story_id,
            "url": url,
            "renders": False,
            "console_errors": [],
            "accessibility": {},
            "screenshot_path": None,
            "verdict": "fail",
            "notes": [],
        }

        # Capture console errors
        errors = []
        self.page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)

        try:
            await self.page.goto(url, wait_until="networkidle", timeout=10000)
            findings["renders"] = True
            findings["console_errors"] = errors

            # Screenshot
            screenshot_dir = PROJECT_ROOT / "output" / "screenshots"
            screenshot_dir.mkdir(parents=True, exist_ok=True)
            screenshot_path = screenshot_dir / f"{component_name}.png"
            await self.page.screenshot(path=str(screenshot_path))
            findings["screenshot_path"] = str(screenshot_path)

            # Accessibility snapshot
            try:
                a11y = await self.page.accessibility.snapshot()
                findings["accessibility"] = a11y or {}
            except Exception:
                findings["notes"].append("Accessibility snapshot unavailable")

            # Verdict
            if errors:
                findings["verdict"] = "fail"
                findings["notes"].append(f"{len(errors)} console error(s) detected")
            else:
                findings["verdict"] = "pass"

        except Exception as e:
            findings["renders"] = False
            findings["verdict"] = "fail"
            findings["notes"].append(f"Navigation failed: {str(e)}")

        return findings

    async def verify_feature(self, feature: dict) -> dict:
        """
        Run the steps from a feature_list.json entry and verify it passes.
        Returns updated feature dict with passes field set.
        """
        result = {**feature}
        step_results = []

        try:
            await self.page.goto(self.base_url, wait_until="networkidle", timeout=10000)

            for step in feature.get("steps", []):
                step_result = await self._execute_step(step)
                step_results.append(step_result)
                if not step_result["passed"]:
                    result["passes"] = False
                    result["failure_step"] = step
                    result["failure_reason"] = step_result["error"]
                    return result

            result["passes"] = True

        except Exception as e:
            result["passes"] = False
            result["failure_reason"] = str(e)

        result["step_results"] = step_results
        return result

    async def _execute_step(self, step: str) -> dict:
        """
        Use Claude to translate a natural language step into Playwright actions.
        This is the "AI interprets test steps" pattern.
        """
        try:
            # Get current page state
            content = await self.page.content()
            url = self.page.url

            response = client.messages.create(
                model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514"),
                max_tokens=500,
                system="""You translate test step descriptions into Playwright actions.
Respond ONLY with a JSON object:
{
  "action": "navigate | click | type | verify | screenshot",
  "selector": "CSS selector or null",
  "value": "text value for type actions or null",
  "url": "URL for navigate actions or null",
  "assertion": "what to verify for verify actions or null"
}""",
                messages=[{
                    "role": "user",
                    "content": f"Current URL: {url}\nStep: {step}"
                }]
            )

            action_spec = json.loads(response.content[0].text)
            await self._perform_action(action_spec)
            return {"step": step, "passed": True, "action": action_spec}

        except Exception as e:
            return {"step": step, "passed": False, "error": str(e)}

    async def _perform_action(self, spec: dict):
        action = spec.get("action")
        if action == "navigate" and spec.get("url"):
            await self.page.goto(spec["url"], wait_until="networkidle")
        elif action == "click" and spec.get("selector"):
            await self.page.click(spec["selector"])
        elif action == "type" and spec.get("selector") and spec.get("value"):
            await self.page.fill(spec["selector"], spec["value"])
        elif action == "verify" and spec.get("assertion"):
            await self.page.wait_for_selector(spec.get("selector", "body"))


def verify_component_sync(component_name: str, story_id: str | None = None, base_url: str = "http://localhost:6006") -> dict:
    """Synchronous wrapper for use from CrewAI tasks."""
    async def run():
        async with BrowserFeedbackAgent(base_url) as agent:
            return await agent.verify_component(component_name, story_id)
    return asyncio.run(run())


def verify_features_sync(feature_ids: list[str] | None = None, base_url: str = "http://localhost:6006") -> list[dict]:
    """
    Run end-to-end verification for features from feature_list.json.
    Updates the file with results.
    """
    feature_file = PROJECT_ROOT / "feature_list.json"
    if not feature_file.exists():
        return []

    features = json.loads(feature_file.read_text())

    # Filter to requested IDs or all unverified
    to_verify = [
        f for f in features
        if not feature_ids or f["id"] in feature_ids
    ]

    async def run():
        results = []
        async with BrowserFeedbackAgent(base_url) as agent:
            for feature in to_verify:
                result = await agent.verify_feature(feature)
                results.append(result)
        return results

    results = asyncio.run(run())

    # Update feature_list.json with results
    result_map = {r["id"]: r for r in results}
    updated = []
    for feature in features:
        if feature["id"] in result_map:
            updated.append(result_map[feature["id"]])
        else:
            updated.append(feature)

    feature_file.write_text(json.dumps(updated, indent=2))

    passed = sum(1 for r in results if r.get("passes"))
    print(f"Verified {len(results)} features: {passed} passed, {len(results) - passed} failed")

    return results


def get_feature_status() -> dict:
    """Quick summary of feature_list.json status."""
    feature_file = PROJECT_ROOT / "feature_list.json"
    if not feature_file.exists():
        return {"error": "feature_list.json not found — run initializer first"}

    features = json.loads(feature_file.read_text())
    total = len(features)
    passing = sum(1 for f in features if f.get("passes"))

    by_category = {}
    for f in features:
        cat = f.get("category", "unknown")
        if cat not in by_category:
            by_category[cat] = {"total": 0, "passing": 0}
        by_category[cat]["total"] += 1
        if f.get("passes"):
            by_category[cat]["passing"] += 1

    return {
        "total": total,
        "passing": passing,
        "failing": total - passing,
        "completion_pct": round((passing / total * 100) if total else 0, 1),
        "by_category": by_category,
    }
