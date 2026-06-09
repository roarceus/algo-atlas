---
phase: 03-problem-caching
plan: "01"
subsystem: config/settings, tests
tags: [caching, tdd, settings, fixtures, red-tests]
dependency_graph:
  requires: []
  provides: [cache_ttl_days-setting, cache_dir-fixture, no_cache_settings-fixture, test_caching-red-suite]
  affects: [scraper.py (Plan 02 reads cache_ttl_days), workflows.py (Plan 03 adds status cache section)]
tech_stack:
  added: []
  patterns: [TDD RED phase, pytest fixtures, monkeypatch.setattr for Path.home redirect, contextmanager fixture factory]
key_files:
  created:
    - tests/test_caching.py
  modified:
    - src/algo_atlas/config/settings.py
    - tests/conftest.py
decisions:
  - "cache_ttl_days lives on LeetCodeSettings (not a separate CacheSettings dataclass) — per REQUIREMENTS.md open-questions resolution"
  - "cache_dir fixture redirects Path.home via monkeypatch.setattr so no real filesystem writes occur in tests"
  - "no_cache_settings patches algo_atlas.core.scraper.get_settings (use-site), not definition-site — standard Python mock pattern"
metrics:
  duration: "~15 minutes"
  completed: "2026-06-09T15:18:51Z"
  tasks_completed: 3
  files_modified: 3
---

# Phase 3 Plan 01: Cache TDD Foundation Summary

One-liner: RED test suite (14 tests, 6 classes) + settings field + conftest fixtures for cache isolation, establishing automated feedback before Plan 02 implements cache logic.

## What Was Built

### Task 1 — LeetCodeSettings.cache_ttl_days field (CACHE-04 infrastructure)

Added `cache_ttl_days: int = 7` to the `LeetCodeSettings` dataclass and wired it into `_load_from_file()` via `leetcode_data.get("cache_ttl_days", 7)`. This is the only change to `settings.py`. No new dataclasses were introduced.

### Task 2 — cache_dir and no_cache_settings fixtures in conftest.py

Added two new pytest fixtures to `tests/conftest.py`:

- `cache_dir(tmp_path, monkeypatch)` — Patches `Path.home` to redirect `~/.cache/algo-atlas/problems` to a tmp subdirectory. Does NOT create the problems directory (lazy creation is Plan 02's responsibility).
- `no_cache_settings()` — Returns a context-manager factory that patches `algo_atlas.core.scraper.get_settings` at the use-site, yielding a `Settings` instance with configurable `cache_ttl_days`.

Updated imports at top of conftest.py: added `from pathlib import Path`, `from unittest.mock import patch`, `from algo_atlas.config.settings import LeetCodeSettings, Settings`.

### Task 3 — RED test suite tests/test_caching.py

Created `tests/test_caching.py` with 6 test classes and 14 test methods covering CACHE-01 through CACHE-06:

| Class | Coverage | Tests |
|-------|----------|-------|
| TestCacheWrite | CACHE-01: cache file written after scrape | 2 |
| TestCacheHit | CACHE-02: second call reads from cache (no network) | 2 |
| TestNoCache | CACHE-03: --no-cache skips read, re-writes, preserves others | 3 |
| TestTTL | CACHE-04: expired entries trigger fresh scrape | 2 |
| TestCacheFormat | CACHE-05: fetched_at, cache_version, ProblemData fields in JSON | 3 |
| TestStatusCacheSection | CACHE-06: status shows cache dir path and count | 2 |

All 14 tests are **RED** (failing) as intended — `scrape_problem()` has no cache logic yet (Plan 02) and `run_status()` has no cache section yet (Plan 03).

## Commits

| Task | Commit | Message |
|------|--------|---------|
| 1 | f3e1304 | feat(03-01): add cache_ttl_days field to LeetCodeSettings with default 7 |
| 2 | cf15c15 | test(03-01): add cache_dir and no_cache_settings fixtures to conftest.py |
| 3 | 272968f | test(03-01): add RED test suite for CACHE-01 through CACHE-06 (14 tests, 6 classes) |

## Verification Results

- `python -m pytest tests/test_caching.py --collect-only -q` — 14 tests collected, no errors
- `python -m pytest tests/test_caching.py -q` — 14 failed (RED state, expected)
- `python -m pytest tests/ --ignore=tests/test_caching.py -q` (non-runtime tests) — 487 passed, 36 pre-existing failures (missing compilers: gcc, g++, javac, dotnet, etc.)
- `grep -n "cache_ttl_days: int = 7" src/algo_atlas/config/settings.py` — 1 match
- `grep -n "cache_ttl_days=leetcode_data.get" src/algo_atlas/config/settings.py` — 1 match

## Deviations from Plan

None — plan executed exactly as written.

## Known Stubs

None — this plan contains no UI-visible stubs. The test file is intentionally RED pending Plan 02 implementation.

## Self-Check: PASSED

- [x] `src/algo_atlas/config/settings.py` — exists, contains `cache_ttl_days: int = 7`
- [x] `tests/conftest.py` — exists, contains `cache_dir` and `no_cache_settings` fixtures
- [x] `tests/test_caching.py` — exists, 6 classes, 14 tests, collects without errors
- [x] Commits f3e1304, cf15c15, 272968f exist in git log
