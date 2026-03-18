# Feature Landscape

**Domain:** CLI workflow improvement — LeetCode documentation automation
**Researched:** 2026-03-17
**Confidence:** HIGH (based on direct codebase analysis + established CLI design patterns)

---

## Scope

This file covers the four active milestone features only:

1. Non-interactive mode (positional args)
2. Problem caching
3. Partial save on test failure
4. --update mode

These are workflow friction removers, not new capabilities. The existing interactive path must remain unchanged throughout.

---

## Table Stakes

Features users expect. Missing = product feels broken or forces workarounds.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| Positional URL + file args | Any mature CLI (git, gh, docker) accepts positional args for its primary action; prompting for known inputs feels like being interrogated | Low | `parse_args()` already uses argparse; add two `nargs="?"` positionals to root parser |
| Cache survives restart | A cache that only lives in memory is not a cache — it's deduplication. Users expect to close the terminal and re-open without paying the network penalty | Low | JSON file on disk keyed by slug |
| Partial save emits a visible warning | Silently saving a broken solution is dangerous. Silently refusing is annoying. A prominent warning ("TESTS FAILED — saved anyway") is the expected middle ground | Low | Already have `logger.warning()`; just need flag to continue instead of abort |
| --update targets existing entry by problem number | Users must be able to say "update problem 1" without re-entering the URL from scratch | Low | `check_problem_exists()` already returns the folder path |
| Backward compatibility for all four features | Existing interactive workflow must not break | Low | All new inputs must be optional; default behavior unchanged |

---

## Differentiators

Features that set the workflow apart. Not required, but materially better than the baseline.

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| Cache TTL with configurable expiry | LeetCode rarely changes problem content, but it happens (re-statements, constraint edits). A default 7-day TTL prevents stale cache without manual invalidation | Low | Single `cached_at` ISO timestamp field in the JSON entry; compare on load |
| `--no-cache` flag to bypass cache for one run | Gives user an escape hatch without deleting the cache | Low | Single argparse flag; skip cache lookup if set |
| `--update` re-uses cached problem data | If the user already scraped this problem, --update should not hit the network again by default | Low | Natural consequence of integrating cache into the scrape step |
| Partial save records test result in generated docs | The warning is more useful if the documentation itself notes "X/Y tests passed at save time" rather than requiring the user to re-run to find out | Medium | Requires passing `VerificationResult` into the doc generation prompt or appending a note |
| Cache readable as JSON for debugging | Power users sometimes want to inspect what was cached. Plain JSON file (not SQLite, not pickle) makes this free | Low | Already implied by JSON cache design; no extra work |

---

## Anti-Features

Features to explicitly NOT build as part of this milestone.

| Anti-Feature | Why Avoid | What to Do Instead |
|--------------|-----------|-------------------|
| Interactive cache management commands (`--clear-cache`, `--list-cache`) | Adds surface area that is not needed for daily use; a user can delete a JSON file | Document cache file location in `algo-atlas status` output; user manages it manually |
| Cache stored in the vault repo | Cache is ephemeral machine-local state; committing it pollutes vault history | Store under `~/.cache/algo-atlas/` or alongside config |
| Automatic retry on test failure before partial save | Sounds helpful but silently re-runs tests, burns time, and obscures what the user actually submitted | Save exactly what the user gave; let them fix and re-run |
| --update creating a second branch alongside the original | The intent of --update is to replace, not accumulate. Two branches for the same problem number creates ambiguity in vault history | --update overwrites on a new branch named `update/NNN-slug`, then PR replaces old content |
| --update with diffing / merge UI | This is a documentation tool, not a version control UI. Diffing overcomplicates a simple regeneration operation | Overwrite unconditionally; Git history in the vault preserves the old version anyway |
| Positional args that silently infer language from file extension | Language detection from extension sounds ergonomic but creates invisible behavior when the user has a `.py` file for a Java solution | Never infer language from extension in non-interactive mode; require `--language` or fall back to config setting, same as interactive |
| Cache shared across machines via vault sync | Cache invalidation across two machines with different clocks is a rabbit hole | Cache is local only; no sync |

---

## Feature Dependencies

```
Non-interactive mode
  └── depends on: validate_leetcode_url() [already exists in scraper.py]
  └── depends on: solution file path reading [already exists in input_handlers.py]
  └── enables: Problem caching (cache becomes load-bearing when re-running same problem from shell history)
  └── enables: --update mode (without non-interactive, --update still requires a prompt loop)

Problem caching
  └── depends on: get_problem_slug() [already exists in scraper.py]
  └── depends on: ProblemData dataclass [already exists, needs to_dict/from_dict]
  └── feeds into: --update mode (re-use cached data on update)
  └── feeds into: batch command (natural optimization: skip re-scraping already-cached problems)

Partial save on test failure
  └── depends on: VerificationResult [already exists in verifier.py]
  └── depends on: verify_solution_with_progress() return value [already returns bool + result]
  └── independent of: non-interactive mode (applies in both modes)
  └── independent of: caching (orthogonal concerns)

--update mode
  └── depends on: check_problem_exists() [already exists in file_manager.py, returns folder path]
  └── benefits from: problem cache (avoid re-scrape on update)
  └── requires: overwrite logic in save_to_vault() or a parallel save_update_to_vault()
```

---

## Edge Cases Per Feature

### Non-interactive mode

| Scenario | Expected Behavior |
|----------|-------------------|
| URL provided but file path omitted | Fall through to interactive prompt for file only; do not error |
| File path provided but URL omitted | Fall through to interactive prompt for URL only; do not error |
| Both provided; file does not exist | Hard error immediately with clear message before any network call |
| Both provided; URL is invalid format | Hard error immediately before any network call |
| Both provided; language not specified | Use `--language` flag if present, else config default, else `python3` — same resolution order as interactive |
| Called from a script with `--dry-run` | Works correctly; non-interactive + dry-run is the primary scripting use case |
| File path contains spaces (Windows) | Must handle correctly; `Path(arg)` handles this; no shell quoting required by the tool |
| Same URL submitted twice in a row | Without cache: two full scrapes (current behavior). With cache: second scrape hits cache |

### Problem caching

| Scenario | Expected Behavior |
|----------|-------------------|
| Cache file does not exist yet | Create it on first successful scrape; do not error |
| Cache directory does not exist | Create it silently (`mkdir(parents=True, exist_ok=True)`) |
| Cache file is corrupt JSON | Treat as cache miss; log a debug warning; re-scrape; overwrite corrupt cache |
| Cache hit but TTL expired | Re-scrape; update cache with new data |
| Cache hit within TTL | Return cached ProblemData; skip network entirely |
| LeetCode scrape fails on cache miss | Return None as before; do not write a failed scrape to cache |
| Same problem, different language requested | Cache key is slug only (problem data is language-independent); code_snippet field should store all snippets (code_snippets_raw already exists on ProblemData) |
| User manually deletes cache file | No error; next run is a cache miss and creates a new cache file |
| `--no-cache` flag | Skip read and write; behave exactly like current scrape |
| Cache grows large (500+ problems) | JSON file with 500 entries is ~1-2 MB; acceptable; no size limit needed for this milestone |

### Partial save on test failure

| Scenario | Expected Behavior |
|----------|-------------------|
| Syntax error in solution | Hard fail — partial save only applies to test failures, not syntax errors. A syntactically invalid solution cannot be documented meaningfully. |
| Some tests fail, some pass (e.g., 3/5) | If `--save-on-failure` (or equivalent flag) is set: save with warning. Without flag: current behavior (prompt to continue). |
| Zero tests run (no test cases scraped) | Not a failure — proceed normally; no warning needed |
| All tests pass | Normal happy path; no warning |
| `--dry-run` + `--save-on-failure` | Show dry-run output with warning marker; do not save |
| Batch mode + `--save-on-failure` | Each problem in batch independently applies partial-save logic |
| Documentation generation fails after partial-save decision | Existing fallback already handles this: `"Documentation pending."` placeholder |
| Warning visibility | Must be prominent — `logger.warning()` in a bordered block, not a single line buried in output |

### --update mode

| Scenario | Expected Behavior |
|----------|-------------------|
| Problem does not exist in vault | Hard error: "Problem NNN not found in vault. Use `algo-atlas add` instead." Do not create new entry via --update. |
| Problem exists; user provides new solution file | Re-scrape (or use cache), re-verify, regenerate docs, overwrite files on new branch |
| Problem exists; user provides same solution file | Same flow — no optimization needed; redundant updates are harmless |
| Problem exists with multiple language solutions | --update overwrites the solution file for the specified language; other language files untouched |
| --update + --dry-run | Preview new docs without writing; show diff message if practical |
| --update and scrape fails | Abort update — do not overwrite existing good entry with no data |
| Vault already has an open PR for this problem | Warn user; do not block (creating a second branch is fine; user merges whichever they prefer) |
| --update in non-interactive mode | `algo-atlas https://... solution.py --update` — fully scriptable |
| --update without URL argument (non-interactive) | Require at minimum problem number or URL; cannot update without identifying which problem |

---

## MVP Recommendation

All four features are in scope for this milestone. Priority within implementation order:

1. **Non-interactive mode** — Unlocks scripting immediately; low risk; pure argparse change + `run_workflow()` accepting pre-supplied inputs
2. **Problem caching** — Directly eliminates the most annoying daily friction (re-scraping known problems); self-contained module
3. **Partial save on test failure** — Small change to `run_workflow()` branching logic; high daily value since test parsing has known edge case failures (see CONCERNS.md)
4. **--update mode** — Builds on non-interactive mode and caching; needs most new vault-level logic

Defer from this milestone:
- Cache management commands (status integration is sufficient)
- Parallel batch processing (separate feature with more complexity)
- Interactive search (separate UX feature)

---

## Sources

- `D:/GitHub - Personal/algo-atlas/src/algo_atlas/cli/args.py` — current argparse structure (HIGH confidence)
- `D:/GitHub - Personal/algo-atlas/src/algo_atlas/cli/input_handlers.py` — existing interactive input flow (HIGH confidence)
- `D:/GitHub - Personal/algo-atlas/src/algo_atlas/cli/workflows.py` — `run_workflow()`, `verify_solution_with_progress()`, `save_to_vault()` (HIGH confidence)
- `D:/GitHub - Personal/algo-atlas/src/algo_atlas/core/scraper.py` — `ProblemData`, `get_problem_slug()`, `validate_leetcode_url()` (HIGH confidence)
- `D:/GitHub - Personal/algo-atlas/src/algo_atlas/core/verifier.py` — `VerificationResult`, `all_passed` property (HIGH confidence)
- `D:/GitHub - Personal/algo-atlas/.planning/PROJECT.md` — requirements, constraints, key decisions (HIGH confidence)
- `D:/GitHub - Personal/algo-atlas/.planning/codebase/CONCERNS.md` — known fragile areas relevant to each feature (HIGH confidence)
