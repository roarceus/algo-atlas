"""Tests for problem caching (CACHE-01 through CACHE-06).

These tests cover the requirements added in Phase 03. They depend on:
- tests/conftest.py fixtures: cache_dir, no_cache_settings, mock_graphql_response
- scrape_problem() gaining a no_cache parameter (Plan 02)
- Cache logic inline in scrape_problem() (Plan 02)
- Status command cache section (Plan 03)
"""

import json
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from algo_atlas.core.scraper import scrape_problem


LEETCODE_URL = "https://leetcode.com/problems/two-sum/"
SLUG = "two-sum"


class TestCacheWrite:
    """CACHE-01: After scraping, problem data is cached to {slug}.json."""

    @patch("algo_atlas.core.scraper._make_request")
    def test_first_scrape_writes_cache_file(
        self, mock_request, mock_graphql_response, cache_dir, no_cache_settings
    ):
        mock_request.return_value = mock_graphql_response["data"]["question"]
        assert not cache_dir.exists()
        with no_cache_settings(cache_ttl_days=7):
            result = scrape_problem(LEETCODE_URL)
        assert result is not None
        cache_file = cache_dir / f"{SLUG}.json"
        assert cache_file.exists(), f"cache file not created at {cache_file}"

    @patch("algo_atlas.core.scraper._make_request")
    def test_cache_directory_is_created_lazily(
        self, mock_request, mock_graphql_response, cache_dir, no_cache_settings
    ):
        mock_request.return_value = mock_graphql_response["data"]["question"]
        assert not cache_dir.exists()
        with no_cache_settings(cache_ttl_days=7):
            scrape_problem(LEETCODE_URL)
        assert cache_dir.exists() and cache_dir.is_dir()


class TestCacheHit:
    """CACHE-02: Re-running the same URL reads from cache (no network)."""

    @patch("algo_atlas.core.scraper._make_request")
    def test_second_call_reads_from_cache(
        self, mock_request, mock_graphql_response, cache_dir, no_cache_settings
    ):
        mock_request.return_value = mock_graphql_response["data"]["question"]
        with no_cache_settings(cache_ttl_days=7):
            first = scrape_problem(LEETCODE_URL)
            assert first is not None
            assert mock_request.call_count == 1
            second = scrape_problem(LEETCODE_URL)
        assert second is not None
        assert second.number == first.number
        assert second.title == first.title
        assert mock_request.call_count == 1, (
            f"expected 1 network call total, got {mock_request.call_count}"
        )

    @patch("algo_atlas.core.scraper._make_request")
    def test_cache_hit_returns_correct_language_snippet(
        self, mock_request, mock_graphql_response, cache_dir, no_cache_settings
    ):
        mock_request.return_value = mock_graphql_response["data"]["question"]
        with no_cache_settings(cache_ttl_days=7):
            scrape_problem(LEETCODE_URL, language="python3")
            py_result = scrape_problem(LEETCODE_URL, language="python3")
            js_result = scrape_problem(LEETCODE_URL, language="javascript")
        assert "class Solution" in py_result.code_snippet
        assert "var twoSum" in js_result.code_snippet
        assert mock_request.call_count == 1


class TestNoCache:
    """CACHE-03: --no-cache skips read, re-writes, preserves other entries."""

    @patch("algo_atlas.core.scraper._make_request")
    def test_no_cache_skips_read(
        self, mock_request, mock_graphql_response, cache_dir, no_cache_settings
    ):
        mock_request.return_value = mock_graphql_response["data"]["question"]
        with no_cache_settings(cache_ttl_days=7):
            scrape_problem(LEETCODE_URL)
            assert mock_request.call_count == 1
            scrape_problem(LEETCODE_URL, no_cache=True)
        assert mock_request.call_count == 2

    @patch("algo_atlas.core.scraper._make_request")
    def test_no_cache_still_writes(
        self, mock_request, mock_graphql_response, cache_dir, no_cache_settings
    ):
        mock_request.return_value = mock_graphql_response["data"]["question"]
        with no_cache_settings(cache_ttl_days=7):
            scrape_problem(LEETCODE_URL)
        cache_file = cache_dir / f"{SLUG}.json"
        original_fetched_at = json.loads(cache_file.read_text())["fetched_at"]

        # Force a different fetched_at by sleeping or rewriting
        import time
        time.sleep(0.01)

        with no_cache_settings(cache_ttl_days=7):
            scrape_problem(LEETCODE_URL, no_cache=True)
        new_fetched_at = json.loads(cache_file.read_text())["fetched_at"]
        assert new_fetched_at != original_fetched_at, (
            "expected fetched_at to be refreshed after no_cache=True scrape"
        )

    @patch("algo_atlas.core.scraper._make_request")
    def test_no_cache_does_not_delete_other_entries(
        self, mock_request, mock_graphql_response, cache_dir, no_cache_settings
    ):
        mock_request.return_value = mock_graphql_response["data"]["question"]
        # Seed an unrelated entry
        cache_dir.mkdir(parents=True, exist_ok=True)
        other = cache_dir / "add-two-numbers.json"
        other.write_text('{"fetched_at": "2020-01-01T00:00:00+00:00", "cache_version": "1", "slug": "add-two-numbers"}')
        assert other.exists()

        with no_cache_settings(cache_ttl_days=7):
            scrape_problem(LEETCODE_URL, no_cache=True)
        assert other.exists(), "unrelated cache entry was deleted by --no-cache"


class TestTTL:
    """CACHE-04: Expired cache entries trigger fresh scrape and overwrite."""

    @patch("algo_atlas.core.scraper._make_request")
    def test_fresh_cache_within_ttl_hits(
        self, mock_request, mock_graphql_response, cache_dir, no_cache_settings
    ):
        mock_request.return_value = mock_graphql_response["data"]["question"]
        with no_cache_settings(cache_ttl_days=7):
            scrape_problem(LEETCODE_URL)
            assert mock_request.call_count == 1
            scrape_problem(LEETCODE_URL)
        assert mock_request.call_count == 1

    @patch("algo_atlas.core.scraper._make_request")
    def test_expired_cache_misses_and_overwrites(
        self, mock_request, mock_graphql_response, cache_dir, no_cache_settings
    ):
        mock_request.return_value = mock_graphql_response["data"]["question"]
        # Seed an expired entry (10 days old, TTL is 7)
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = cache_dir / f"{SLUG}.json"
        old_time = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
        cache_file.write_text(json.dumps({
            "fetched_at": old_time,
            "cache_version": "1",
            "number": 1, "title": "Stale", "slug": SLUG, "difficulty": "Easy",
            "description": "stale", "examples": [], "constraints": [],
            "test_cases": [], "code_snippet": "stale", "topic_tags": [],
            "hints": [], "code_snippets_raw": [],
        }))

        with no_cache_settings(cache_ttl_days=7):
            result = scrape_problem(LEETCODE_URL)
        assert mock_request.call_count == 1
        assert result is not None
        assert result.title == "Two Sum"
        new_fetched_at = json.loads(cache_file.read_text())["fetched_at"]
        assert new_fetched_at != old_time


class TestCacheFormat:
    """CACHE-05: Cache entries include fetched_at and cache_version."""

    @patch("algo_atlas.core.scraper._make_request")
    def test_cache_file_has_fetched_at_field(
        self, mock_request, mock_graphql_response, cache_dir, no_cache_settings
    ):
        mock_request.return_value = mock_graphql_response["data"]["question"]
        with no_cache_settings(cache_ttl_days=7):
            scrape_problem(LEETCODE_URL)
        data = json.loads((cache_dir / f"{SLUG}.json").read_text())
        assert "fetched_at" in data
        # Must be parseable as ISO-8601 UTC
        dt = datetime.fromisoformat(data["fetched_at"])
        assert dt.tzinfo is not None, "fetched_at must be timezone-aware"

    @patch("algo_atlas.core.scraper._make_request")
    def test_cache_file_has_cache_version_field(
        self, mock_request, mock_graphql_response, cache_dir, no_cache_settings
    ):
        mock_request.return_value = mock_graphql_response["data"]["question"]
        with no_cache_settings(cache_ttl_days=7):
            scrape_problem(LEETCODE_URL)
        data = json.loads((cache_dir / f"{SLUG}.json").read_text())
        assert data.get("cache_version") == "1"

    @patch("algo_atlas.core.scraper._make_request")
    def test_cache_file_contains_problem_data_fields(
        self, mock_request, mock_graphql_response, cache_dir, no_cache_settings
    ):
        mock_request.return_value = mock_graphql_response["data"]["question"]
        with no_cache_settings(cache_ttl_days=7):
            scrape_problem(LEETCODE_URL)
        data = json.loads((cache_dir / f"{SLUG}.json").read_text())
        for field in ("number", "title", "slug", "difficulty", "code_snippets_raw"):
            assert field in data, f"missing required field {field}"
        assert data["slug"] == SLUG
        assert data["number"] == 1
        assert isinstance(data["code_snippets_raw"], list)
        assert len(data["code_snippets_raw"]) == 13


class TestStatusCacheSection:
    """CACHE-06: status command shows cache dir and cached problem count."""

    def test_status_shows_cache_dir_path(self, cache_dir, capsys):
        # Seed a couple of fake cache files
        cache_dir.mkdir(parents=True, exist_ok=True)
        (cache_dir / "two-sum.json").write_text("{}")
        (cache_dir / "add-two-numbers.json").write_text("{}")

        from algo_atlas.cli.workflows import run_status
        from algo_atlas.utils.logger import get_logger

        logger = get_logger(verbose=False)
        run_status(logger)
        captured = capsys.readouterr()
        output = captured.out + captured.err
        assert str(cache_dir) in output or "algo-atlas" in output and ".cache" in output

    def test_status_shows_cached_problem_count(self, cache_dir, capsys):
        cache_dir.mkdir(parents=True, exist_ok=True)
        (cache_dir / "two-sum.json").write_text("{}")
        (cache_dir / "add-two-numbers.json").write_text("{}")
        (cache_dir / "three-sum.json").write_text("{}")

        from algo_atlas.cli.workflows import run_status
        from algo_atlas.utils.logger import get_logger

        logger = get_logger(verbose=False)
        run_status(logger)
        captured = capsys.readouterr()
        output = captured.out + captured.err
        assert "Cached problems" in output
        assert "3" in output
