# Phase 3: Problem Caching - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-06-08
**Phase:** 03-problem-caching
**Areas discussed:** Cache layer placement

---

## Cache Layer Placement

### Where should cache logic live?

| Option | Description | Selected |
|--------|-------------|----------|
| Inside scrape_problem() | Cache transparent to callers; --no-cache becomes a param | ✓ |
| New wrapper get_problem_data() | scrape_problem() stays pure; callers switch to wrapper | |
| In workflows.py at call site | Explicit in orchestration layer; duplicated for batch | |

**User's choice:** Inside `scrape_problem()` — transparent to callers.

---

### Inline or CacheManager class?

| Option | Description | Selected |
|--------|-------------|----------|
| Self-contained in scrape_problem() | Inline JSON read/write; simpler, fewer files | ✓ |
| CacheManager class in core/cache.py | Separate class for all cache I/O; more testable in isolation | |

**User's choice:** Self-contained inline in `scrape_problem()`.

---

## Claude's Discretion

- batch + --no-cache behavior (per-item vs whole run)
- `cache_ttl_days` placement (LeetCodeSettings vs new CacheSettings)
- `status` display detail beyond path + count
- `cache_version` initial value
- Cache directory creation timing (eager vs lazy)
- `--no-cache` arg propagation signature through workflow chain

## Deferred Ideas

None.
