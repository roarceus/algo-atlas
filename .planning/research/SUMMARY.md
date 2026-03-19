# Research Summary — AlgoAtlas CLI Improvements

**Project:** AlgoAtlas CLI Improvements (Milestone)
**Synthesized:** 2026-03-17
**Research files:** STACK.md, FEATURES.md, ARCHITECTURE.md, PITFALLS.md

---

## Executive Summary

AlgoAtlas is a mature Python CLI tool (v1.15.0) that automates LeetCode solution documentation. This milestone adds four workflow friction-removers: non-interactive (positional arg) mode, local problem caching, partial save on test failure, and an `--update` mode for re-generating existing vault entries. None of these features require new libraries or architectural overhauls — all are implementable with stdlib tools (`json`, `pathlib`, `dataclasses`) and targeted changes to two files that already centralize workflow logic (`args.py` and `workflows.py`).

The research is grounded entirely in direct codebase inspection of v1.15.0, giving all four areas HIGH confidence. The existing architecture cleanly separates CLI dispatch, core logic, language support, configuration, and utilities into five layers with clear boundaries. Every proposed feature has an identified integration point that respects those boundaries: cache logic wraps `scrape_problem_with_progress()` in `workflows.py` (not inside `scraper.py`), partial save changes only the return-value interpretation in `run_workflow()`, and `--update` adds a boolean parameter to `save_to_vault()` rather than creating a parallel code path.

The most significant risk across all four features is backward compatibility: the existing interactive workflow must remain fully intact. Six critical pitfalls identify exactly how each feature can silently break the interactive loop, the subcommand dispatch, or the vault state. The prevention strategies are specific and actionable — most require a single design decision made before writing any implementation code (e.g., where to short-circuit the `while True` loop, which layer owns cache I/O, whether `--update` defaults to no-PR).

---

## Key Findings

### From STACK.md — Technology Decisions

- **No new dependencies required.** All four features use only stdlib (`json`, `dataclasses`, `pathlib`) and existing abstractions already in the codebase.
- **Cache storage:** Slug-keyed JSON files at `~/.cache/algo-atlas/problems/{slug}.json`. Follows the existing `~/.config/algo-atlas/` convention. Human-readable, debuggable, no third-party library needed.
- **Cache key:** Problem slug (stable, already extracted by `get_problem_slug()` in `scraper.py`). Must store `fetched_at` timestamp for TTL support.
- **Positional args:** `nargs='?'` on root parser — standard argparse behavior. No ambiguity with existing subcommands because URLs always start with `https://`.
- **Non-interactive trigger:** Root-level positional args, not a new `run` subcommand. Subcommand would add friction (`algo-atlas run URL file`) vs. goal of a one-liner (`algo-atlas URL file`).
- **`--update` branch naming:** `update/{number}-{slug}` prefix, distinct from `add/{number}-{slug}`, to prevent collision with previously-merged or open PR branches.

### From FEATURES.md — Feature Scope and Priorities

**Table stakes (must-have for milestone):**
- Positional URL + file args — any mature CLI accepts positional args for its primary action
- Cache survives terminal restart — in-memory deduplication is not a cache
- Partial save emits a prominent warning (not silent save, not silent abort)
- `--update` requires the problem to already exist in vault (fails fast if not found)
- All four features must preserve backward compatibility for interactive mode

**Differentiators worth including:**
- `--no-cache` flag for one-run bypass (escape hatch without deleting cache)
- Cache TTL with configurable expiry (default 7 days; `cached_at` ISO timestamp in JSON entry)
- Cache is plain JSON (readable by power users without tooling)
- Partial save records `N/M tests passed` note in generated documentation

**Explicitly out of scope for this milestone:**
- Interactive cache management commands (`--clear-cache`, `--list-cache`) — visible in `status` is enough
- Cache stored in vault repo — cache is machine-local ephemeral state
- `--update` in batch mode — interaction with batch error-continue logic adds complexity
- `--update` with diff/merge UI — this is a doc tool, not a VCS UI
- Auto-detecting language from file extension in non-interactive mode — creates invisible behavior

**Implementation priority order:** Non-interactive (1) → Partial save (2) → Problem caching (3) → `--update` (4)

**Feature dependencies:**
- Non-interactive mode enables `--update` (makes it fully scriptable)
- Problem caching feeds into `--update` (avoids re-scrape on update)
- Partial save is orthogonal to caching; depends only on `VerificationResult.all_passed`

### From ARCHITECTURE.md — Integration Points

The codebase has five layers; all four features integrate cleanly without crossing layer boundaries:

| Feature | Primary Layer | New Files | Modified Files |
|---------|--------------|-----------|----------------|
| Non-interactive mode | CLI | none | `args.py`, `workflows.py` |
| Problem caching | Core | `core/cache.py` | `workflows.py`, optionally `config/settings.py` |
| Partial save | CLI/Core boundary | none | `workflows.py` |
| `--update` mode | CLI + Utils | none | `args.py`, `workflows.py`, `utils/file_manager.py` |

**Key integration specifics:**
- **Non-interactive:** Resolve `url` and `solution_code` in `main()` before calling `run_workflow()`. Pass as parameters. Do not read `args` inside `run_workflow()`. Short-circuit the `while True` loop at `main()` level when both positional args are present.
- **Cache:** Wrap at `workflows.py::scrape_problem_with_progress()` — keeps `scraper.py` a pure network module. Pattern: check cache → if hit return; else scrape → store → return.
- **Partial save:** Change `verify_solution_with_progress()` return type from `bool` to `(syntax_valid: bool, all_passed: bool)`. `run_workflow()` gates on `syntax_valid` (hard fail) vs. `all_passed` (soft warn + continue).
- **`--update`:** Add `update: bool = False` parameter to `save_to_vault()`. When True: require `check_problem_exists()` to return a path (fail if not found); skip `create_problem_folder()`; use `update/` branch prefix; optionally skip auto-PR.

**Build order based on dependencies:**
1. Non-interactive mode (unblocks scripted testing of all other features)
2. Partial save (self-contained, low risk, `workflows.py` only)
3. Problem caching (new module, benefits from non-interactive for scripted verification)
4. `--update` mode (most vault-level logic, requires vault entries to exist for testing)

### From PITFALLS.md — Critical Risks

**Top 6 critical pitfalls and their prevention:**

1. **Breaking the interactive loop (Pitfall 1):** Adding `if args.url` branches inside `run_workflow()` creates a hybrid function that silently interferes with the interactive loop. Prevention: keep `run_workflow()` pure; resolve inputs at `main()` before calling it; short-circuit the `while True` loop at `main()` level.

2. **Cache key staleness / collision (Pitfall 2):** Slug-only cache key becomes stale if LeetCode renames a problem. Prevention: include `fetched_at` timestamp and `cache_version` field in every cache entry; implement configurable TTL (default 7 days).

3. **Cache coupled to scraper internals (Pitfall 3):** Adding cache inside `scrape_problem()` gives `scraper.py` two responsibilities. Prevention: cache wraps at `workflows.py` level only — `scraper.py` stays a pure network module.

4. **Partial save overwrites a previously-passing entry (Pitfall 4):** `save_to_vault()` overwrites unconditionally. Prevention: before any partial save, call `check_problem_exists()`; if entry exists and `--update` is not set, emit error and abort.

5. **`--update` branch name collision with open PRs (Pitfall 5):** `generate_branch_name()` is deterministic; if an open branch exists remotely, `git checkout -b` fails. Prevention: use `update/` prefix, distinct from `add/` prefix, for all update branches.

6. **Positional args conflict with subcommands (Pitfall 6):** Argparse can interpret `algo-atlas batch file.txt` as `url=batch, file=file.txt`. Prevention: verify `nargs='?'` positionals coexist correctly with existing subparsers; add regression test for all existing subcommand invocations after adding positionals.

**Notable moderate pitfalls:**
- Cache files have no version field → silent `TypeError` when `ProblemData` fields change (add `cache_version: 1` from day one)
- Partial save warning lost in batch summary → `BatchResult` needs three states (success / partial / failed), not two
- `--update` difficulty mismatch → can create duplicate vault entries at `Easy/` and `Medium/` paths simultaneously

---

## Implications for Roadmap

### Suggested Phase Structure

#### Phase 1 — Non-Interactive Mode
**Rationale:** Pure argparse change with no external dependencies. Unblocks scripted testing of every subsequent feature. Lowest risk: two files changed, both already well-understood.

**Delivers:** `algo-atlas https://leetcode.com/problems/two-sum/ solution.py` one-liner with no prompts; single-run exit (no "process another?" loop in scripted mode); backward-compatible (bare `algo-atlas` still works interactively.

**Features from FEATURES.md:** Positional URL + file args, backward compatibility.

**Must avoid:** Pitfall 1 (hybrid `run_workflow()`), Pitfall 6 (subcommand conflict), Pitfall 10 (loop still runs in non-interactive mode).

**Research flag:** Standard pattern — no additional phase research needed.

---

#### Phase 2 — Partial Save on Test Failure
**Rationale:** Entirely self-contained to `workflows.py`. The return-type change to `verify_solution_with_progress()` is a prerequisite for `--update` mode's correct behavior (Pitfall 4 coordination). Build before caching to avoid a merge conflict hot zone in `workflows.py`.

**Delivers:** `--partial-save` flag; prominent warning in output and in generated docs; three-state `BatchResult` (success / partial / failed); syntax errors still hard-fail.

**Features from FEATURES.md:** Partial save with warning, `N/M tests passed` note in docs, batch summary distinguishes partial saves.

**Must avoid:** Pitfall 4 (overwriting passing entry — coordinate with `--update` check), Pitfall 8 (warning lost in batch).

**Research flag:** Standard pattern — no additional phase research needed.

---

#### Phase 3 — Problem Caching
**Rationale:** New module with the most design surface area (key strategy, TTL, version field, status visibility). Keeping this after Phase 1 means the cache can be verified via scripted runs. The cache integration in `workflows.py` touches a different call site than Phase 2 (no merge conflict risk).

**Delivers:** `core/cache.py` module; slug-keyed JSON cache at `~/.cache/algo-atlas/problems/`; `--no-cache` bypass flag; configurable TTL (default 7 days); `cache_version` field for forward compatibility; cache section in `algo-atlas status`.

**Features from FEATURES.md:** Persistent cache, `--no-cache`, TTL, human-readable JSON, cache visibility in status.

**Must avoid:** Pitfall 2 (slug key staleness — include `fetched_at` + TTL from day one), Pitfall 3 (scraper coupling — wrap in `workflows.py` only), Pitfall 7 (no version field), Pitfall 11 (not visible in status), Pitfall 13 (logger called at module import time).

**Research flag:** Standard pattern — no additional phase research needed. However, TTL default and cache version strategy should be validated against `ProblemData` dataclass field stability before finalizing.

---

#### Phase 4 — `--update` Mode
**Rationale:** Most vault-level logic; benefits from Phase 1 (scriptable test runs), Phase 2 (partial save + `check_problem_exists()` coordination), and Phase 3 (cache avoids re-scrape on update). Build last because functional testing requires vault entries to already exist.

**Delivers:** `--update` flag on default command; `update/` branch prefix; overwrite-in-place behavior for existing vault entries; difficulty-change detection; default no-PR (opt-in with `--pr`); graceful fallthrough to add flow if problem not found.

**Features from FEATURES.md:** `--update` detects existing entry, re-generates docs, overwrites solution file for specified language, is fully scriptable in non-interactive mode, aborts (not silently continues) if scrape fails.

**Must avoid:** Pitfall 4 (partial save without `--update` guard), Pitfall 5 (branch name collision), Pitfall 9 (difficulty mismatch creates duplicate entries), Pitfall 12 (unwanted PR spam — default no-PR for updates).

**Research flag:** Standard pattern — no additional phase research needed. Difficulty-change handling (Pitfall 9) may require a small spike on `git mv` behavior within `git_ops.py` if that code path has never been exercised.

---

### Cross-Phase Coordination Points

1. **`workflows.py` hot zone:** Phases 1, 2, 3, and 4 all touch `workflows.py`. Phases 2 and 3 can be developed in parallel (they touch different functions: `verify_solution_with_progress()` vs. `scrape_problem_with_progress()`), but should be merged in order (Phase 2 before Phase 3) to keep review surface clean.

2. **`args.py` is shared:** Phases 1, 2 (--no-cache), and 4 (--update) all modify `args.py`. These changes are additive (new flags only) and should not conflict, but each phase's PR should be reviewed against the current `args.py` state.

3. **`check_problem_exists()` is load-bearing for both Phase 2 (Pitfall 4) and Phase 4:** The guard that prevents partial save from overwriting a passing entry is the same call used by `--update` to confirm the entry exists. Both phases depend on the same function behaving correctly.

---

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | All claims derived from direct codebase inspection of v1.15.0; no training-data assumptions |
| Features | HIGH | Based on codebase analysis + clear PROJECT.md requirements; edge cases documented with specific expected behaviors |
| Architecture | HIGH | Integration points identified by reading actual function signatures and call sites, not inferred |
| Pitfalls | HIGH | Pitfalls grounded in actual code paths (not general advice); warning signs and phase mapping provided for each |

**Overall confidence: HIGH**

**Gaps that need attention during planning:**

- `git mv` behavior in `git_ops.py` for difficulty-change handling in `--update` mode (Pitfall 9) — may need a targeted spike if this code path has not been exercised
- Whether `config/settings.py` should expose a `cache_ttl_days` setting (ARCHITECTURE.md says "add optional `cache_path` to `LeetCodeSettings`"; STACK.md says "do not add a `cache_path` config key") — these two files contradict each other; the planning phase should make a final decision and record it
- `BatchResult` data structure — its current shape determines how much refactoring Phase 2's three-state requirement causes; inspect before estimating Phase 2 scope

---

## Sources

Aggregated from research files:

- `src/algo_atlas/cli/args.py` (v1.15.0) — direct inspection
- `src/algo_atlas/cli/workflows.py` (v1.15.0) — direct inspection
- `src/algo_atlas/cli/input_handlers.py` (v1.15.0) — direct inspection
- `src/algo_atlas/cli/batch.py` (v1.15.0) — direct inspection
- `src/algo_atlas/core/scraper.py` (v1.15.0) — direct inspection
- `src/algo_atlas/core/verifier.py` (v1.15.0) — direct inspection
- `src/algo_atlas/utils/vault_files.py` (v1.15.0) — direct inspection
- `src/algo_atlas/utils/file_manager.py` (v1.15.0) — direct inspection
- `src/algo_atlas/config/settings.py` (v1.15.0) — direct inspection
- `.planning/PROJECT.md` — active requirements and key decisions
- `.planning/codebase/ARCHITECTURE.md` — prior codebase analysis (2026-03-14)
- `.planning/codebase/CONCERNS.md` — known fragile areas and tech debt
- `.planning/codebase/CONVENTIONS.md` — logger singleton pattern, import conventions
- Python `argparse` standard library documentation — `nargs='?'` optional positionals
- XDG cache directory convention — `~/.cache/{app}/`
