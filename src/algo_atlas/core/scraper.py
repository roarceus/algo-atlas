"""LeetCode problem scraper using GraphQL API."""

import dataclasses
import json
import random
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html import unescape
from pathlib import Path
from typing import Optional

import requests

from algo_atlas.config.settings import get_settings
from algo_atlas.utils.logger import get_logger

# LeetCode GraphQL endpoint
LEETCODE_GRAPHQL_URL = "https://leetcode.com/graphql"

# Cache schema version. Bump when the on-disk JSON shape changes incompatibly.
CACHE_VERSION = "1"

# User agents for rotation
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
]

# GraphQL query for problem details
PROBLEM_QUERY = """
query getProblem($titleSlug: String!) {
    question(titleSlug: $titleSlug) {
        questionId
        questionFrontendId
        title
        titleSlug
        difficulty
        content
        exampleTestcases
        codeSnippets {
            lang
            langSlug
            code
        }
        topicTags {
            name
            slug
        }
        hints
    }
}
"""


@dataclass
class ProblemData:
    """Container for scraped problem data."""

    number: int
    title: str
    slug: str
    difficulty: str
    description: str
    examples: list[dict]
    constraints: list[str]
    test_cases: list[str]
    code_snippet: str
    topic_tags: list[str]
    hints: list[str]
    code_snippets_raw: list[dict] = None

    def __post_init__(self):
        if self.code_snippets_raw is None:
            self.code_snippets_raw = []


def validate_leetcode_url(url: str) -> bool:
    """Validate if URL is a valid LeetCode problem URL.

    Args:
        url: URL to validate.

    Returns:
        True if valid LeetCode problem URL, False otherwise.
    """
    pattern = r"^https?://(www\.)?leetcode\.com/problems/[\w-]+/?$"
    return bool(re.match(pattern, url))


def get_problem_slug(url: str) -> Optional[str]:
    """Extract problem slug from LeetCode URL.

    Args:
        url: LeetCode problem URL.

    Returns:
        Problem slug if valid URL, None otherwise.
    """
    pattern = r"leetcode\.com/problems/([\w-]+)"
    match = re.search(pattern, url)
    return match.group(1) if match else None


def _get_random_user_agent() -> str:
    """Get a random user agent for request rotation."""
    return random.choice(USER_AGENTS)


def _make_request(
    slug: str,
    timeout: int = 30,
    max_retries: int = 3,
    retry_delay: int = 2,
) -> Optional[dict]:
    """Make GraphQL request with retry logic and exponential backoff.

    Args:
        slug: Problem slug.
        timeout: Request timeout in seconds.
        max_retries: Maximum retry attempts.
        retry_delay: Base delay between retries in seconds.

    Returns:
        Response data dict if successful, None otherwise.
    """
    headers = {
        "Content-Type": "application/json",
        "User-Agent": _get_random_user_agent(),
        "Referer": f"https://leetcode.com/problems/{slug}/",
    }

    payload = {
        "query": PROBLEM_QUERY,
        "variables": {"titleSlug": slug},
    }

    logger = get_logger()
    logger.debug(f"[Scraper] GET {LEETCODE_GRAPHQL_URL} (slug={slug!r})")

    for attempt in range(max_retries):
        try:
            logger.debug(f"[Scraper] Attempt {attempt + 1}/{max_retries}")
            response = requests.post(
                LEETCODE_GRAPHQL_URL,
                json=payload,
                headers=headers,
                timeout=timeout,
            )
            logger.debug(f"[Scraper] HTTP {response.status_code}")
            response.raise_for_status()

            data = response.json()
            if "errors" in data:
                logger.debug(f"[Scraper] GraphQL errors: {data['errors']}")
                return None

            logger.debug("[Scraper] Response OK")
            return data.get("data", {}).get("question")

        except requests.RequestException as e:
            logger.debug(f"[Scraper] Request failed: {e}")
            if attempt < max_retries - 1:
                # Exponential backoff
                wait_time = retry_delay * (2**attempt)
                logger.debug(f"[Scraper] Retrying in {wait_time}s...")
                time.sleep(wait_time)
            continue

    logger.debug("[Scraper] All attempts exhausted")
    return None


def _parse_html_content(html: str) -> tuple[str, list[dict], list[str]]:
    """Parse HTML content to extract description, examples, and constraints.

    Args:
        html: Raw HTML content from LeetCode.

    Returns:
        Tuple of (description, examples, constraints).
    """
    # Unescape HTML entities
    html = unescape(html)

    # Remove HTML tags for plain text description
    description = re.sub(r"<[^>]+>", "", html)
    description = re.sub(r"\n{3,}", "\n\n", description)
    description = description.strip()

    # Extract examples
    examples = []
    example_pattern = r"Example\s*(\d+)[:\s]*(.*?)(?=Example\s*\d+|Constraints|$)"
    example_matches = re.findall(example_pattern, html, re.DOTALL | re.IGNORECASE)

    for num, content in example_matches:
        # Clean up the content
        content = re.sub(r"<[^>]+>", "", content)
        content = content.strip()

        # Try to extract input/output
        input_match = re.search(r"Input:\s*(.+?)(?=Output:|$)", content, re.DOTALL)
        output_match = re.search(
            r"Output:\s*(.+?)(?=Explanation:|$)", content, re.DOTALL
        )
        explanation_match = re.search(r"Explanation:\s*(.+?)$", content, re.DOTALL)

        example = {
            "number": int(num),
            "input": input_match.group(1).strip() if input_match else "",
            "output": output_match.group(1).strip() if output_match else "",
            "explanation": (
                explanation_match.group(1).strip() if explanation_match else ""
            ),
        }
        examples.append(example)

    # Extract constraints
    constraints = []
    constraint_pattern = r"Constraints:</strong></p>\s*<ul>(.*?)</ul>"
    constraint_match = re.search(constraint_pattern, html, re.DOTALL)

    if constraint_match:
        constraint_items = re.findall(r"<li>(.*?)</li>", constraint_match.group(1))
        for item in constraint_items:
            # Clean HTML and decode entities
            clean = re.sub(r"<[^>]+>", "", item)
            clean = clean.strip()
            if clean:
                constraints.append(clean)

    return description, examples, constraints


def extract_test_cases(example_testcases: str) -> list[str]:
    """Extract test cases from LeetCode example testcases string.

    Args:
        example_testcases: Raw testcases string from GraphQL response.

    Returns:
        List of individual test case strings.
    """
    if not example_testcases:
        return []

    # Split by newlines and filter empty lines
    cases = [
        case.strip() for case in example_testcases.strip().split("\n") if case.strip()
    ]
    return cases


def _get_code_snippet(
    code_snippets: list[dict],
    language: Optional[str] = None,
) -> str:
    """Extract code snippet for the requested language.

    Args:
        code_snippets: List of code snippet dicts from GraphQL.
        language: Language slug (e.g. "python3", "javascript").
                  Defaults to Python when None.

    Returns:
        Code snippet string or empty string if not found.
    """
    if language is None:
        # Default: try python3 first, fall back to python
        for snippet in code_snippets:
            if snippet.get("langSlug") == "python3":
                return snippet.get("code", "")
        for snippet in code_snippets:
            if snippet.get("langSlug") == "python":
                return snippet.get("code", "")
        return ""

    # Look up by the language registry if available
    try:
        from algo_atlas.languages import get_language

        lang = get_language(language)
        if lang is not None:
            slugs = lang.info().leetcode_slugs
            for slug in slugs:
                for snippet in code_snippets:
                    if snippet.get("langSlug") == slug:
                        return snippet.get("code", "")
            return ""
    except ImportError:
        pass

    # Direct slug match as fallback
    for snippet in code_snippets:
        if snippet.get("langSlug") == language:
            return snippet.get("code", "")

    return ""


def _get_cache_path(slug: str) -> Path:
    """Return the cache file path for a given problem slug.

    Path: ~/.cache/algo-atlas/problems/{slug}.json
    """
    return Path.home() / ".cache" / "algo-atlas" / "problems" / f"{slug}.json"


def _read_cache(cache_path: Path, ttl_days: int) -> Optional[dict]:
    """Return cached dict if present and within TTL, else None.

    Never raises. Corrupt, unreadable, or expired cache returns None
    (treated as a miss). Mirrors Pattern 2 in 03-RESEARCH.md.
    """
    if not cache_path.exists():
        return None
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        fetched_at = datetime.fromisoformat(data["fetched_at"])
        age = datetime.now(timezone.utc) - fetched_at
        if age > timedelta(days=ttl_days):
            return None
        return data
    except Exception:
        return None


def _dict_to_problem_data(data: dict, language: Optional[str]) -> "ProblemData":
    """Reconstruct ProblemData from a cache dict, recomputing code_snippet.

    Strips cache metadata keys (fetched_at, cache_version) before construction.
    Recomputes code_snippet from code_snippets_raw + language so a cached entry
    works for any language request (Pitfall 2).
    """
    problem_fields = {f.name for f in dataclasses.fields(ProblemData)}
    kwargs = {k: v for k, v in data.items() if k in problem_fields}
    problem = ProblemData(**kwargs)
    problem.code_snippet = _get_code_snippet(
        problem.code_snippets_raw or [], language
    )
    return problem


def _write_cache(cache_path: Path, problem_data: "ProblemData") -> None:
    """Write ProblemData to cache file. Never raises — logs at debug on failure."""
    logger = get_logger()
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_entry = {
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "cache_version": CACHE_VERSION,
            **dataclasses.asdict(problem_data),
        }
        cache_path.write_text(
            json.dumps(cache_entry, indent=2), encoding="utf-8"
        )
        logger.debug(f"[Cache] WRITE: {problem_data.slug}")
    except Exception as e:
        logger.debug(f"[Cache] Write failed (non-fatal): {e}")


def scrape_problem(
    url: str,
    language: Optional[str] = None,
    no_cache: bool = False,
) -> Optional[ProblemData]:
    """Scrape LeetCode problem data from URL with transparent local cache.

    Cache location: ~/.cache/algo-atlas/problems/{slug}.json
    TTL: settings.leetcode.cache_ttl_days (default 7)

    Args:
        url: LeetCode problem URL.
        language: Language slug for code snippet selection. Defaults to Python.
        no_cache: When True, skip cache read but still write after fresh scrape.

    Returns:
        ProblemData if successful, None otherwise.
    """
    logger = get_logger()

    if not validate_leetcode_url(url):
        return None

    slug = get_problem_slug(url)
    if not slug:
        return None

    settings = get_settings()
    cache_path = _get_cache_path(slug)

    # Cache read (skipped when no_cache=True) — CACHE-02, CACHE-04
    if not no_cache:
        cached = _read_cache(cache_path, settings.leetcode.cache_ttl_days)
        if cached is not None:
            logger.debug(f"[Cache] HIT: {slug}")
            return _dict_to_problem_data(cached, language)
        logger.debug(f"[Cache] MISS: {slug}")

    # Network request (existing logic unchanged)
    data = _make_request(
        slug=slug,
        timeout=settings.leetcode.timeout,
        max_retries=settings.leetcode.max_retries,
        retry_delay=settings.leetcode.retry_delay,
    )

    if not data:
        return None

    # Parse content
    content = data.get("content", "") or ""
    description, examples, constraints = _parse_html_content(content)

    # Extract other fields
    code_snippets = data.get("codeSnippets", []) or []
    topic_tags = [tag.get("name", "") for tag in (data.get("topicTags", []) or [])]
    hints = data.get("hints", []) or []
    test_cases = extract_test_cases(data.get("exampleTestcases", ""))

    problem_data = ProblemData(
        number=int(data.get("questionFrontendId", 0)),
        title=data.get("title", ""),
        slug=data.get("titleSlug", slug),
        difficulty=data.get("difficulty", ""),
        description=description,
        examples=examples,
        constraints=constraints,
        test_cases=test_cases,
        code_snippet=_get_code_snippet(code_snippets, language),
        topic_tags=topic_tags,
        hints=hints,
        code_snippets_raw=code_snippets,
    )

    # Cache write — always after a fresh scrape, even when no_cache=True (CACHE-03)
    _write_cache(cache_path, problem_data)

    return problem_data
