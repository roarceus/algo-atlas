---
phase: 03-problem-caching
plan: 02
subsystem: caching
tags: [json, pathlib, datetime, cache, cli, argparse]

# Dependency graph
requires:
  - phase: 03-01
    provides: "cache_ttl_days field in LeetCodeSettings, RED test suite in tests/test_caching.py, cache_dir and no_cache_settings fixtures in conftest.py"
provides:
  - "Cache-aware scrape_problem with no_cache parameter, CACHE_VERSION constant"
  - "Four private helpers: _get_cache_path, _read_cache, _dict_to_problem_data, _write_cache"
  - "--no-cache flag on root parser and batch subparser"
  - "no_cache threaded end-to-end through run_workflow, scrape_problem_with_progress, process_batch_item"
affects: [03-03]

# Tech tracking
tech-stack:
  added: ["dataclasses (stdlib stdlib module import)", "json (stdlib)", "datetime/timedelta/timezone (stdlib)", "pathlib.Path (stdlib)"]
  patterns:
    - "Cache file at Path.home()/.cache/algo-atlas/problems/{slug}.json — lazy mkdir on write"
    - "Cache helpers prefixed with _ (private): _get_cache_path, _read_cache, _dict_to_problem_data, _write_cache"
    - "Cache I/O wrapped in try/except — never raises; logs at debug on failure"
    - "no_cache propagation follows partial_save pattern: same placement in every signature"

key-files:
  created: []
  modified:
    - "src/algo_atlas/core/scraper.py — cache helpers + no_cache param on scrape_problem"
    - "src/algo_atlas/cli/args.py — --no-cache flag on root + batch parsers"
    - "src/algo_atlas/cli/workflows.py — no_cache on scrape_problem_with_progress + run_workflow + main() calls"
    - "src/algo_atlas/cli/batch.py — no_cache on process_batch_item + run_batch call"
    - "tests/test_scraper.py — test_scrape_failure uses no_cache=True to avoid stale cache hit"

key-decisions:
  - "Cache write is always performed after a fresh scrape, even when no_cache=True — ensures cache stays up to date"
  - "code_snippet recomputed from code_snippets_raw on cache hit (Pitfall 2) — one cached entry serves any language request"
  - "CACHE_VERSION = '1' (string, not int) — tests assert data.get('cache_version') == '1'"
  - "test_scrape_failure updated with no_cache=True to avoid spurious hit from prior test run; valid fix since the test's intent is to test network failure handling"

patterns-established:
  - "All new cli flags follow --partial-save placement pattern (adjacent in both root and batch parsers)"
  - "no_cache threaded through every call site as keyword argument with getattr(args, 'no_cache', False) for safety"

requirements-completed: [CACHE-01, CACHE-02, CACHE-03, CACHE-04, CACHE-05]

# Metrics
duration: 35min
completed: 2026-06-09
---

# Phase 3 Plan 02: Problem Caching — Cache Read/Write + --no-cache Flag Summary

**scrape_problem now writes ~/.cache/algo-atlas/problems/{slug}.json on first hit and returns cached ProblemData within TTL; --no-cache flag wired end-to-end through all CLI call chains**

## Performance

- **Duration:** ~35 min
- **Started:** 2026-06-09T16:00:00Z
- **Completed:** 2026-06-09T16:35:00Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments

- Implemented cache read/write inline in `scrape_problem()` with transparent TTL check and lazy directory creation
- Cache hit recomputes `code_snippet` from `code_snippets_raw` for the requested language (Pitfall 2 — one entry serves all languages)
- Added `--no-cache` flag to both root and batch parsers, threaded through all four call sites
- 12 cache tests (5 classes: Write, Hit, NoCache, TTL, Format) turned GREEN

## Task Commits

Each task was committed atomically:

1. **Task 1: Implement cache logic inline in scrape_problem** - `ac52110` (feat)
2. **Task 2: Add --no-cache flag and thread through workflows + batch** - `8590dd4` (feat)

**Plan metadata:** (docs commit follows)

## Files Created/Modified

- `src/algo_atlas/core/scraper.py` — Added `dataclasses`, `json`, `datetime`, `pathlib` imports; `CACHE_VERSION = "1"` constant; four private helpers (`_get_cache_path`, `_read_cache`, `_dict_to_problem_data`, `_write_cache`); `scrape_problem` gains `no_cache: bool = False` parameter with cache read before network and cache write after fresh scrape
- `src/algo_atlas/cli/args.py` — `--no-cache` flag added to root parser (after `--partial-save`) and batch subparser (after `--partial-save`)
- `src/algo_atlas/cli/workflows.py` — `no_cache` parameter on `scrape_problem_with_progress` and `run_workflow`; both `main()` call sites pass `no_cache=getattr(args, "no_cache", False)`
- `src/algo_atlas/cli/batch.py` — `no_cache` parameter on `process_batch_item`; `run_batch` passes `no_cache=getattr(args, "no_cache", False)`
- `tests/test_scraper.py` — `test_scrape_failure` updated to use `no_cache=True` to prevent stale cache hit from polluting the network-failure test

## Decisions Made

- **Cache write always happens after fresh scrape** even when `no_cache=True`. This ensures the cache is refreshed (re-cached) on a forced re-scrape — consistent with the "still re-caches" semantics in the help text.
- **code_snippet recomputed on cache hit** from `code_snippets_raw` using the requested `language` parameter. This prevents cached Python snippets from being returned for JavaScript requests. Pattern mirrors `_get_code_snippet` reuse.
- **CACHE_VERSION = "1" as string** — test assertions use `== "1"` (string). A version bump would require clearing or migrating cached entries.
- **test_scrape_failure updated with no_cache=True** — the test's intent is to verify network failure handling; with caching active, a stale real cache entry causes the test to return data instead of None. The fix is semantically correct.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed test_scrape_failure to use no_cache=True**
- **Found during:** Task 1 (scrape_problem implementation)
- **Issue:** After implementing cache, `test_scrape_failure` in `test_scraper.py` started failing because a cached `two-sum.json` entry from a prior local test run was returned instead of `None`. The test patches `_make_request` to return `None` but the cache read happens before the network call.
- **Fix:** Added `no_cache=True` to the `scrape_problem` call in `test_scrape_failure`. This is semantically correct — the test is testing network-level failure, not cache behavior.
- **Files modified:** `tests/test_scraper.py`
- **Verification:** `python -m pytest tests/test_scraper.py -x -v` — 25 passed
- **Committed in:** `ac52110` (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 — bug: stale cache hit broke existing test)
**Impact on plan:** Single-line test fix. No scope creep. All 25 scraper tests pass.

## Issues Encountered

- **Editable install pointing to wrong worktree:** The editable `pip install -e` was pointing to the parallel `agent-a37692cfe8eb5a0dc` worktree. Tests were loading the OLD `scraper.py` (without cache code) and always failing. Fixed by running `pip install -e .` from this worktree before testing.
- **Plan 01 changes not in branch:** This worktree was based off `main` (before Plan 01 ran). Needed to `git merge feature/phase-3-problem-caching` to bring in `cache_ttl_days`, `test_caching.py`, and conftest fixtures before Task 1 could proceed.

## Known Stubs

None — cache read/write fully wired; no placeholder data flows to UI or tests.

## Next Phase Readiness

- Plan 02 complete: all 5 cache test classes (Write/Hit/NoCache/TTL/Format) GREEN
- `TestStatusCacheSection` remains RED (2 tests) — awaiting Plan 03 (status command cache section)
- `--no-cache` flag operational end-to-end
- Plan 03 requires `run_status()` to display cache directory path and cached problem count

---
*Phase: 03-problem-caching*
*Completed: 2026-06-09*
