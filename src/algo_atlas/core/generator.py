"""Claude AI integration for documentation generation."""

import json
import shutil
import subprocess
from dataclasses import dataclass
from typing import Any, Optional

from algo_atlas.core.scraper import ProblemData
from algo_atlas.utils.logger import get_logger
from algo_atlas.utils.prompts import (
    get_documentation_prompt,
    get_expected_outputs_prompt,
)


@dataclass
class GenerationResult:
    """Result of Claude generation."""

    success: bool
    content: Optional[str] = None
    error: Optional[str] = None


def check_claude_installed() -> bool:
    """Check if Claude CLI is installed and accessible.

    Returns:
        True if Claude CLI is available, False otherwise.
    """
    return shutil.which("claude") is not None


def call_claude(
    prompt: str, max_tokens: int = 4096, timeout: int = 300
) -> GenerationResult:
    """Call Claude CLI with a prompt.

    Passes the prompt via stdin to avoid command-line length limits
    and escaping issues on Windows.

    Args:
        prompt: The prompt to send to Claude.
        max_tokens: Maximum tokens in response.
        timeout: Timeout in seconds (default 300s / 5 minutes).

    Returns:
        GenerationResult with response or error.
    """
    logger = get_logger()

    if not check_claude_installed():
        return GenerationResult(
            success=False,
            error="Claude CLI not installed. Install with: npm install -g @anthropic-ai/claude-code",
        )

    logger.debug("[Claude] Command: claude -p --output-format text")
    logger.debug(f"[Claude] Prompt length: {len(prompt)} chars")

    try:
        # Pass prompt via stdin to avoid Windows command-line length/escaping issues
        result = subprocess.run(
            ["claude", "-p", "--output-format", "text"],
            input=prompt,
            capture_output=True,
            text=True,
            timeout=timeout,
        )

        logger.debug(f"[Claude] Return code: {result.returncode}")
        if result.stderr:
            logger.debug(f"[Claude] Stderr: {result.stderr[:500]}")

        if result.returncode != 0:
            return GenerationResult(
                success=False,
                error=f"Claude CLI error: {result.stderr}",
            )

        logger.debug(
            f"[Claude] Raw output ({len(result.stdout)} chars):\n{result.stdout[:2000]}"
        )

        return GenerationResult(
            success=True,
            content=result.stdout.strip(),
        )

    except subprocess.TimeoutExpired:
        return GenerationResult(
            success=False,
            error=f"Claude CLI timed out after {timeout} seconds",
        )
    except FileNotFoundError:
        return GenerationResult(
            success=False,
            error="Claude CLI not found in PATH",
        )
    except Exception as e:
        return GenerationResult(
            success=False,
            error=f"Unexpected error: {str(e)}",
        )


def generate_documentation(
    problem: ProblemData,
    solution_code: str,
) -> GenerationResult:
    """Generate documentation for a LeetCode solution.

    Args:
        problem: Scraped problem data.
        solution_code: Python solution code.

    Returns:
        GenerationResult with markdown documentation.
    """
    prompt = get_documentation_prompt(
        number=problem.number,
        title=problem.title,
        difficulty=problem.difficulty,
        topics=problem.topic_tags,
        description=problem.description,
        constraints=problem.constraints,
        examples=problem.examples,
        solution_code=solution_code,
    )

    result = call_claude(prompt)

    if result.success and result.content:
        raw = result.content
        result.content = _clean_generated_content(result.content)
        if raw != result.content:
            get_logger().debug("[Claude] Content cleaned (preamble/fences removed)")

    return result


def _clean_generated_content(content: str) -> str:
    """Clean up Claude's generated markdown content.

    Removes preamble text, code fences, and other artifacts.

    Args:
        content: Raw content from Claude.

    Returns:
        Cleaned markdown content.
    """
    import re

    content = content.strip()

    # Remove markdown code fence if Claude wrapped the output
    if content.startswith("```markdown"):
        content = content[11:]
    elif content.startswith("```md"):
        content = content[5:]
    elif content.startswith("```"):
        content = content[3:]

    if content.endswith("```"):
        content = content[:-3]

    content = content.strip()

    # If content contains code fence with markdown inside, extract it
    fence_match = re.search(r"```(?:markdown|md)?\s*\n(.*?)```", content, re.DOTALL)
    if fence_match:
        # Check if the fenced content looks like the actual README
        fenced = fence_match.group(1).strip()
        if fenced.startswith("#"):
            content = fenced

    # Remove preamble text before the first heading
    # Look for patterns like "Here's the README..." followed by actual content
    lines = content.split("\n")
    first_heading_idx = None
    for i, line in enumerate(lines):
        if line.strip().startswith("#"):
            first_heading_idx = i
            break

    if first_heading_idx is not None and first_heading_idx > 0:
        # Check if there's preamble text before the heading
        preamble = "\n".join(lines[:first_heading_idx]).strip()
        # If preamble looks like conversational text, remove it
        if any(
            phrase in preamble.lower()
            for phrase in [
                "here's",
                "here is",
                "i've",
                "i have",
                "the readme",
                "content for",
                "documentation for",
                "below is",
            ]
        ):
            content = "\n".join(lines[first_heading_idx:])

    return content.strip()


def generate_expected_outputs(
    problem: ProblemData,
    test_cases: list[str],
) -> Optional[list[Any]]:
    """Generate expected outputs for test cases using Claude.

    Args:
        problem: Scraped problem data.
        test_cases: List of test case input strings.

    Returns:
        List of expected outputs, or None if generation failed.
    """
    if not test_cases:
        return None

    prompt = get_expected_outputs_prompt(
        number=problem.number,
        title=problem.title,
        description=problem.description,
        test_inputs=test_cases,
    )

    result = call_claude(prompt)

    if not result.success or not result.content:
        return None

    # Parse JSON response
    try:
        content = result.content.strip()

        # Remove markdown code fence if present
        if content.startswith("```json"):
            content = content[7:]
        if content.startswith("```"):
            content = content[3:]
        if content.endswith("```"):
            content = content[:-3]

        outputs = json.loads(content.strip())

        if isinstance(outputs, list):
            return outputs

    except json.JSONDecodeError:
        pass

    return None


def build_readme_content(
    problem: ProblemData,
    documentation: str,
    tests_passed: Optional[int] = None,
    tests_run: Optional[int] = None,
) -> str:
    """Build final README content with header.

    Args:
        problem: Problem data.
        documentation: Generated documentation markdown.
        tests_passed: Number of tests passed (for partial-save banner).
        tests_run: Total tests run (for partial-save banner).

    Returns:
        Complete README content.
    """
    # Build partial-save banner (only when counts explicitly provided)
    banner = ""
    if tests_passed is not None and tests_run is not None:
        banner = (
            f"> \u26a0\ufe0f **Partial Save** \u2014 "
            f"{tests_passed}/{tests_run} test cases passed. "
            f"Solution may be incomplete.\n\n"
        )

    # Add problem header if not present
    header = f"# {problem.number}. {problem.title}\n\n"
    header += f"**Difficulty:** {problem.difficulty}\n\n"
    header += f"**Topics:** {', '.join(problem.topic_tags)}\n\n"
    header += "**LeetCode Link:** [Problem]"
    header += f"(https://leetcode.com/problems/{problem.slug}/)\n\n"
    header += "---\n\n"

    # Assemble final content
    if documentation.startswith("#"):
        result = documentation
    else:
        result = header + documentation

    return banner + result
