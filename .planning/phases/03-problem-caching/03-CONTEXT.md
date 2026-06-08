# Phase 3: Problem Caching - Context

**Gathered:** 2026-06-08
**Status:** Ready for planning

<domain>
## Phase Boundary

Add a transparent local cache for scraped LeetCode problem data. After any successful
scrape, the result is written to `~/.cache/algo-atlas/problems/{slug}.json`. On
subsequent runs of the same problem, the cached file is read instead of making a
network request. Cache entries expire after a configurable TTL (default 7 days).
Users can bypass the cache for a single run with `--no-cache`. The `status` command
gains a cache directory path and cached problem count.

</domain>

<decisions>
## Implementation Decisions

### Cache Layer Placement
- **D-01:** Cache logic lives **inside `scrape_problem()`** — the function checks the
  cache before making a network request and writes to cache on a successful scrape.
  Callers (`workflows.py`, `batch.py`) are unchanged; caching is transparent to the
  orchestration layer.
- **D-02:** `--no-cache` becomes a parameter passed into `scrape_problem()` (not
  checked in the callers). When `True`, the cache read is skipped and the result is
  re-cached after a fresh scrape.
- **D-03:** Cache logic is **self-contained inline** in `scrape_problem()` — no
  separate `CacheManager` class or `core/cache.py` module. Inline read/write for
  JSON files is simple enough that a dedicated class adds structure without benefit.

### Claude's Discretion
- Whether `--no-cache` is threaded through from `workflows.py`/`batch.py` as a
  positional arg or keyword arg to `scrape_problem()` — planner decides the signature.
- Whether `--no-cache` flag attaches to root parser, batch subparser, or both —
  planner should follow the `--partial-save` pattern (root + batch parsers in
  `args.py`).
- Resolution of the ARCHITECTURE.md vs STACK.md contradiction on `cache_ttl_days`:
  planner to read both and decide whether `cache_ttl_days` goes into the existing
  `LeetCodeSettings` dataclass or a new `CacheSettings` dataclass. Either is
  acceptable; keep it consistent with existing settings patterns.
- Batch mode behavior: since cache is inside `scrape_problem()`, each batch item
  automatically benefits from caching. Whether `--no-cache` in batch mode applies
  per-item or to the whole run — planner decides.
- `cache_version` initial value and bump strategy — planner decides (e.g., `"1"` or
  current package version).
- `status` display format for CACHE-06: path + count is the minimum; planner may
  add staleness indicator (count of entries past TTL) if it fits naturally in the
  existing status output style.
- Cache directory creation: whether `~/.cache/algo-atlas/problems/` is created
  eagerly (on startup) or lazily (on first write) — planner decides.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Requirements
- `.planning/REQUIREMENTS.md` §CACHE — Problem Caching (CACHE-01 through CACHE-06) —
  the six acceptance criteria for this phase; cache path, TTL default, fields, and
  `--no-cache` behavior are all specified here

### Architecture
- `.planning/codebase/ARCHITECTURE.md` — module structure; `scrape_problem()` is the
  integration point; `workflows.py` is the hot zone shared across phases
- `.planning/codebase/STACK.md` — check against ARCHITECTURE.md re: `cache_ttl_days`
  config key placement (contradiction flagged in STATE.md)

### Key Source Files
- `src/algo_atlas/core/scraper.py` — `scrape_problem()` function (primary integration
  point), `get_problem_slug()`, `ProblemData` dataclass
- `src/algo_atlas/config/settings.py` — `LeetCodeSettings` dataclass; `cache_ttl_days`
  field goes here or in a new `CacheSettings`; resolve the contradiction before
  touching
- `src/algo_atlas/cli/args.py` — where `--no-cache` flag gets added (follow
  `--partial-save` pattern: root parser + batch subparser)
- `src/algo_atlas/cli/workflows.py` — thread `no_cache` arg from CLI through to
  `scrape_problem()`; hot zone — keep changes minimal
- `src/algo_atlas/cli/status.py` (or equivalent) — where CACHE-06 status output is added

No external specs — requirements fully captured in REQUIREMENTS.md and decisions above.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `scrape_problem(url, language)` in `scraper.py`: The sole function to wrap with
  cache logic. Returns `Optional[ProblemData]`. Adding `no_cache: bool = False`
  parameter keeps it backward-compatible.
- `ProblemData` dataclass: Already JSON-serializable fields (strings, lists). Cache
  write = `json.dumps(dataclasses.asdict(problem_data))`. Cache read = reconstruct
  from dict. `fetched_at` and `cache_version` are metadata fields added to the JSON
  file, NOT to the `ProblemData` dataclass itself.
- `get_problem_slug(url)`: Already extracts the slug from a URL — use this to derive
  the cache file path (`~/.cache/algo-atlas/problems/{slug}.json`).
- `LeetCodeSettings` in `settings.py`: Natural home for `cache_ttl_days: int = 7` if
  no contradiction found; otherwise add `CacheSettings` following the same dataclass
  pattern.
- `logger` (Rich-based): Existing `logger.debug()` calls in scraper for HTTP requests —
  add a cache hit log at `debug` level, cache miss at `debug`, cache write at `debug`.
  No new log levels needed.

### Established Patterns
- `~/.config/algo-atlas/` is the existing config directory convention — `~/.cache/`
  follows the same `~`-based path pattern and is consistent with XDG spec.
- `--dry-run` and `--partial-save` are root-level flags that also appear on batch
  subparser — `--no-cache` should follow this exact pattern.
- `settings.py` uses dataclass composition: `Settings` contains `LeetCodeSettings`,
  `VerifierSettings`, etc. Adding to `LeetCodeSettings` is zero friction; a new
  `CacheSettings` adds a field to `Settings` and a new dataclass.
- `sys.exit(1)` on hard failures — cache read/write errors should log a warning and
  fall through to a fresh scrape (never hard-fail due to cache I/O).

### Integration Points
- `scrape_problem()` in `scraper.py` — primary change point (D-01)
- `run_workflow()` in `workflows.py` — pass `no_cache` arg through to `scrape_problem()`
- `process_batch_item()` in `batch.py` — same: pass `no_cache` arg through
- `main()` / `run_workflow()` call chain for `--no-cache` flag propagation
- `status` command output — add cache section after existing sections (follows
  established status display pattern)

</code_context>

<specifics>
## Specific Ideas

No specific UI or format preferences expressed — open to standard approaches for all
display and naming choices.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 03-problem-caching*
*Context gathered: 2026-06-08*
