# Domain Pitfalls

**Domain:** Python CLI tool — adding non-interactive mode, local caching, partial save, and --update mode
**Project:** AlgoAtlas
**Researched:** 2026-03-17

---

## Critical Pitfalls

Mistakes that cause rewrites, broken existing workflows, or silent data corruption.

---

### Pitfall 1: Breaking the Interactive Loop When Adding Positional Args

**What goes wrong:** `run_workflow()` currently calls `get_leetcode_url(logger)` and `get_solution_code(logger)` as interactive prompts inside the `while True` loop in `main()`. Adding positional args (`url`, `file`) to the root parser and then branching inside the existing workflow function turns that function into a hybrid that is hard to reason about and easy to break.

**Why it happens:** The natural impulse is to modify `run_workflow()` to "also accept args" — add an `if args.url` branch before each prompt. But the loop in `main()` wraps the whole call: `while True: run_workflow(...)`. When non-interactive, this loop should run exactly once and exit; when interactive, it should loop. If the branching is done inside `run_workflow()` rather than at the call site, the loop behavior diverges in subtle ways that tests don't catch.

**Consequences:**
- Non-interactive mode loops back asking "Process another problem?" after completing
- Interactive mode silently skips prompts if positional args happen to be present
- Both modes share state that makes them mutually interfering

**Prevention:** Keep `run_workflow()` pure — it should not touch `args` at all. Instead, resolve inputs before calling it. In `main()`, detect non-interactive mode early (both `url` and `file` present) and call a dedicated `run_non_interactive(logger, vault_path, url, file, ...)` function that calls `run_workflow()` once and returns. The existing `while True` loop only runs in interactive mode. This makes both paths independently testable.

**Warning signs:**
- `run_workflow()` signature grows to include `Optional[str]` for url and file
- The word "or" appears in a function docstring: "prompts user or uses args"
- A single function has both `logger.prompt(...)` calls and `args.url` references

**Phase mapping:** Non-interactive mode feature (Phase 1 of any roadmap).

---

### Pitfall 2: Cache Key Collision Between Problem Slug and Problem Number

**What goes wrong:** LeetCode URLs contain the title slug (e.g., `two-sum`), but the scraper returns `ProblemData.number` (e.g., `1`) and `ProblemData.slug`. If the cache is keyed by slug alone, a problem re-scraped after a title change (LeetCode occasionally renames problems) returns stale data. If keyed by number alone, problems with the same number across different accounts/environments cause incorrect cache hits.

**Why it happens:** The slug is in the URL (easy to derive before scraping), but the number requires a completed scrape. Developers choose slug as the cache key to enable pre-scrape cache lookup. This works until it doesn't.

**Consequences:**
- Stale problem descriptions/test cases served from cache after LeetCode renames a problem
- If slug changes, the old cached entry is an orphan that never expires
- Test cases from cache diverge from actual problem, causing false test passes/fails

**Prevention:** Key the cache by slug (needed for pre-scrape lookup), but store the fetched-at timestamp and the problem number inside the cached entry. On load, verify `cached_entry.number == expected_number_from_url` if derivable, or flag as potentially stale if age exceeds TTL (e.g., 7 days). Design the TTL to be configurable in settings, not hardcoded.

**Warning signs:**
- Cache key construction uses only the slug extracted from the URL regex
- No `fetched_at` timestamp field in the cached data structure
- No TTL logic at all ("we can add expiry later")

**Phase mapping:** Problem caching feature.

---

### Pitfall 3: Cache Bypasses the Scraper Abstraction and Couples to Network Logic

**What goes wrong:** The cache is added directly into `scrape_problem()` in `scraper.py` — a `if cache_hit: return cached` block at the top of the function. This is convenient but means `scraper.py` now has two responsibilities: network I/O and cache I/O. When the cache needs to be flushed, invalidated, or bypassed (e.g., `--force-rescrape`), callers must reach inside the scraper module's internals.

**Why it happens:** `scrape_problem()` is the single call site that all callers use. Adding cache there requires no changes to `workflows.py` or `batch.py`. It feels like a local change.

**Consequences:**
- Testing the scraper requires the cache to be present or mocked
- A `--force-rescrape` flag must be threaded through `scrape_problem()` signature, then through `scrape_problem_with_progress()`, then through `run_workflow()` — touching 3+ functions
- Cache logic is untestable in isolation from network logic

**Prevention:** Wrap the cache as a layer in `workflows.py` (`scrape_problem_with_progress()`), not inside `scraper.py`. The pattern is: check cache → if hit, return; else call `scrape_problem()` → store result in cache → return. `scraper.py` stays a pure network module. The cache module is a separate `core/problem_cache.py` with `get()`, `set()`, `invalidate()` methods.

**Warning signs:**
- `scraper.py` imports `pathlib.Path` or `json` for the first time (new cache I/O dependencies)
- `scrape_problem()` adds a `use_cache: bool = True` parameter
- Cache path is constructed from `get_settings()` inside `scraper.py`

**Phase mapping:** Problem caching feature.

---

### Pitfall 4: Partial Save Silently Overwrites a Previously Passing Entry

**What goes wrong:** `--partial-save` (or equivalent save-with-warning behavior) writes docs to the vault even when tests fail. If the same problem already has a vault entry from a previous run where tests passed, the partial save overwrites that passing entry with a degraded one. The user has no record that the previous entry existed.

**Why it happens:** `save_to_vault()` calls `create_problem_folder()` with `exist_ok=True` then `save_solution_file()` and `save_markdown()` which overwrite unconditionally. The existing `check_problem_exists()` check in `save_to_vault()` only logs a note and continues.

**Consequences:**
- Vault now contains a regression: a problem that previously passed tests now has a partial/warning entry
- The vault README stats are updated (problem count unchanged), hiding the regression
- No audit trail of what changed

**Prevention:** Before any partial save, call `check_problem_exists()` and if the problem exists, require an explicit `--update` flag to overwrite. Partial save (save-with-warning) should only apply to genuinely new vault entries. If the entry exists and `--update` is not set, emit an error: "Problem already in vault. Use --update to overwrite."

**Warning signs:**
- `save_to_vault()` does not call `check_problem_exists()` before writing in the partial-save path
- The words "partial" and "overwrite" appear in the same code comment
- `create_problem_folder()` is called before the partial-save decision is made

**Phase mapping:** Partial save feature; must be coordinated with --update mode feature.

---

### Pitfall 5: --update Mode Creates a New Branch Instead of Updating the Existing One

**What goes wrong:** `save_to_vault()` generates a branch name from the problem number and title (e.g., `add/1-two-sum`). If the problem already has a merged PR, `generate_branch_name()` returns the same branch name that was already deleted after merge. `create_and_checkout_branch()` creates a fresh branch from main, which is correct. But if the problem has an open (unmerged) PR, the branch already exists on remote, and `git checkout -b` fails with "branch already exists."

**Why it happens:** `generate_branch_name()` is deterministic — same problem, same name. This is intentional for new entries but becomes a collision for updates.

**Consequences:**
- `create_and_checkout_branch()` fails, `save_to_vault()` returns `False`, nothing is saved
- User sees a cryptic "Failed to create branch" error with no explanation
- If the error is silently swallowed, the function returns `True` incorrectly

**Prevention:** For `--update` mode, generate a distinct branch name variant, e.g., `update/1-two-sum` or `update/1-two-sum-2026-03-17`. Alternatively, detect the collision and append a timestamp suffix. The branch naming logic should accept a `mode: Literal["add", "update"]` parameter to select the prefix.

**Warning signs:**
- `generate_branch_name()` is called identically in both add and update paths
- No branch existence check before `git checkout -b`
- Error message from git is swallowed or logged only at DEBUG level

**Phase mapping:** --update mode feature.

---

### Pitfall 6: Argparse Positional Args Conflict With Subcommands

**What goes wrong:** The current `parse_args()` uses a subparser structure (`status`, `search`, `batch`) with the default run command at the root level (no subcommand). Adding positional args `url` and `file` to the root parser means argparse must disambiguate `algo-atlas https://leetcode.com/... solution.py` from `algo-atlas batch file.txt`. Argparse resolves this by consuming positional args greedily, which can cause `batch` to be interpreted as the `url` argument if the user omits the `batch` keyword.

**Why it happens:** Python's argparse does not cleanly support both subcommands and root-level positional args. The disambiguation depends on argument order and is non-obvious to users.

**Consequences:**
- `algo-atlas batch file.txt` is misinterpreted as `url=batch`, `file=file.txt`
- Error message is confusing: "Invalid LeetCode URL: batch"
- Breaks backward compatibility for batch users

**Prevention:** Make positional args optional with `nargs="?"` and detect the non-interactive case by presence of both values, not by arg position. Better: add a dedicated `run` subcommand (`algo-atlas run <url> <file>`) and keep root-level interactive as the default when no subcommand or positional args are given. This avoids the ambiguity entirely. The PROJECT.md decision was "positional args for URL + file" — validate that this doesn't conflict with subcommand dispatch before implementing.

**Warning signs:**
- `parser.add_argument("url", nargs="?")` added to the root parser that also has subparsers
- No test for `algo-atlas batch file.txt` after adding positional args
- The phrase "optional positionals" appears in the argparse setup

**Phase mapping:** Non-interactive mode feature (Phase 1).

---

## Moderate Pitfalls

---

### Pitfall 7: Cache File Format Has No Version Field

**What goes wrong:** The cache is initially written as a flat JSON file (e.g., `{"slug": "two-sum", "number": 1, "title": "...", ...}`). When additional fields are added to `ProblemData` (e.g., `hints`, `code_snippets_raw`), old cache files silently lack those fields. The `ProblemData` dataclass instantiation from the cache dict raises a `TypeError` or silently skips fields depending on how deserialization is done.

**Prevention:** Include a `"cache_version": 1` field in every cache entry. On load, if `cache_version` is absent or mismatched, treat the entry as a miss and re-scrape. This is a one-line check that prevents all future migration pain.

**Warning signs:**
- Cache serialization is `json.dumps(dataclasses.asdict(problem))`
- Cache deserialization is `ProblemData(**json.loads(data))` without version check
- No migration path mentioned in the implementation

**Phase mapping:** Problem caching feature.

---

### Pitfall 8: Partial Save Warning Is Lost in Batch Mode

**What goes wrong:** In single-problem mode, the partial save emits a `logger.warning(...)` that the user sees immediately. In batch mode (`batch.py`), each problem's output is either summarized or suppressed to keep batch output clean. A partial save warning buried in per-item output is easy to miss, and the batch summary may show "5/5 succeeded" when one of those five was a partial save.

**Prevention:** Batch result tracking (`BatchResult`) must distinguish between full success, partial save (with warning), and failure as three separate states — not just pass/fail. The batch summary should call out partial saves explicitly: "4 succeeded, 1 partial (tests failed), 0 failed."

**Warning signs:**
- `BatchResult` is a boolean or only has `success: bool`
- Batch summary logs counts from `result.success` without checking for partial state
- Partial save path returns `True` from the workflow function

**Phase mapping:** Partial save feature (batch interaction).

---

### Pitfall 9: --update Does Not Handle Difficulty Changes

**What goes wrong:** A problem might be moved between difficulty levels by LeetCode (rare but happens). If the vault entry exists at `Easy/1. Two Sum/` but the problem is now scraped as `Medium`, `create_problem_folder()` creates a new folder at `Medium/1. Two Sum/` and writes the files there — while the old entry at `Easy/1. Two Sum/` remains. The vault now has duplicate entries.

**Prevention:** In `--update` mode, after scraping, check whether the existing folder's difficulty matches the scraped difficulty. If not, either move the folder (rename in git with `git mv` to preserve history) or warn the user and proceed to the correct location. At minimum, remove the old entry before creating the new one.

**Warning signs:**
- `check_problem_exists()` return value is not inspected for the difficulty path in the update flow
- `create_problem_folder()` is called without checking whether an existing folder at a different difficulty path should be cleaned up

**Phase mapping:** --update mode feature.

---

### Pitfall 10: Non-Interactive Mode Still Triggers the "Process Another Problem?" Loop

**What goes wrong:** The main loop in `main()` wraps `run_workflow()` in `while True` and asks "Process another problem?" after each run. If non-interactive detection is done inside `run_workflow()` but the loop stays in `main()`, a non-interactive run completes correctly and then hangs waiting for user input on "Process another problem?" — a blocking `input()` call with no TTY in CI.

**Prevention:** Non-interactive mode must short-circuit the loop at the `main()` level, not inside `run_workflow()`. The call structure should be:

```python
if args.url and args.file:
    run_non_interactive(...)
    return
# interactive loop below
while True:
    run_workflow(...)
    if not logger.confirm(...):
        break
```

**Warning signs:**
- `while True` loop in `main()` is not modified when adding non-interactive support
- Non-interactive check is inside `run_workflow()` which returns before reaching the loop's confirm prompt — but the prompt fires anyway because it's in `main()`, not in `run_workflow()`

**Phase mapping:** Non-interactive mode feature.

---

## Minor Pitfalls

---

### Pitfall 11: Cache Directory Is Not Cleaned Up by `algo-atlas status`

**What goes wrong:** The cache stores JSON files on disk. The `status` command already checks vault, Claude CLI, and language runtimes. If the cache directory is not shown in `status`, users have no visibility into how large the cache has grown or where it lives. A 500-problem cache can accumulate 5-50 MB of JSON files that users don't know about.

**Prevention:** Add a "Cache" section to `run_status()` that shows: cache directory path, number of cached problems, total cache size, and oldest entry age. This also validates the cache directory is accessible.

**Phase mapping:** Problem caching feature (nice-to-have, not blocking).

---

### Pitfall 12: `--update` Mode Opens a New PR Even When the Problem's PR Is Already Merged

**What goes wrong:** In `save_to_vault()`, a PR is created for every successful save. For `--update`, this means a PR is opened every time the user re-documents a problem, even if they just ran it to refresh the docs and don't need a PR review. Users get PR notification spam.

**Prevention:** For `--update` mode, make PR creation opt-in with a `--pr` flag rather than automatic. Default behavior for `--update` should commit and push but not open a PR. Document this as a deliberate behavioral difference from the `add` flow.

**Phase mapping:** --update mode feature.

---

### Pitfall 13: Verbose Flag State Is Not Passed Into Cache Operations

**What goes wrong:** The logger singleton is initialized with `verbose=True/False` early in `main()`. Cache read/write operations added to `workflows.py` or a new `problem_cache.py` will call `get_logger()` which returns the already-initialized singleton with the correct verbose state. However, if the cache module initializes its own logger at import time (before `main()` sets `verbose`), debug messages will be silently suppressed even with `--verbose`.

**Prevention:** Never call `get_logger()` at module import time. Always call it inside functions. This is already the convention in the codebase (CONVENTIONS.md: "Call `get_logger()` in modules, don't instantiate directly") — the cache module must follow this same pattern.

**Warning signs:**
- `logger = get_logger()` appears at module level (outside any function) in `problem_cache.py`
- Cache debug messages use `print()` instead of `logger.debug()`

**Phase mapping:** Problem caching feature.

---

## Phase-Specific Warnings

| Phase Topic | Likely Pitfall | Mitigation |
|-------------|---------------|------------|
| Non-interactive args | Positional args conflict with subcommands (Pitfall 6) | Prototype argparse behavior with all existing subcommands before writing any workflow code |
| Non-interactive args | Interactive loop still runs in non-interactive mode (Pitfall 10) | Short-circuit at `main()` level, not inside `run_workflow()` |
| Problem caching | Scraper abstraction broken by in-lining cache (Pitfall 3) | Cache as a layer in `workflows.py`, not inside `scraper.py` |
| Problem caching | Cache key collision / stale data (Pitfall 2) | Include `fetched_at` and TTL from day one; keyed by slug |
| Problem caching | Cache files incompatible after ProblemData changes (Pitfall 7) | Add `cache_version` field before writing first cache entry |
| Problem caching | No visibility into cache in `status` command (Pitfall 11) | Add cache section to `run_status()` in same phase |
| Partial save | Overwrites existing passing entry (Pitfall 4) | Gate partial save behind `check_problem_exists()` check; require `--update` if entry exists |
| Partial save | Warning lost in batch output (Pitfall 8) | Three-state `BatchResult` before implementing partial save in batch |
| --update mode | Branch name collision with open PRs (Pitfall 5) | Use `update/` prefix in branch name, distinct from `add/` prefix |
| --update mode | Difficulty mismatch creates duplicate vault entries (Pitfall 9) | Check existing entry difficulty before writing; clean up old path |
| --update mode | Unwanted PR spam (Pitfall 12) | Default: no PR for `--update`; opt-in with `--pr` flag |

---

## Sources

- Codebase analysis: `src/algo_atlas/cli/args.py`, `src/algo_atlas/cli/workflows.py`, `src/algo_atlas/cli/input_handlers.py`, `src/algo_atlas/utils/vault_files.py`, `src/algo_atlas/core/scraper.py` (direct inspection, HIGH confidence)
- Codebase concerns: `.planning/codebase/CONCERNS.md` (existing tech debt and known bugs, HIGH confidence)
- Codebase conventions: `.planning/codebase/CONVENTIONS.md` (logger singleton pattern, import rules, HIGH confidence)
- Project requirements: `.planning/PROJECT.md` (active features, constraints, key decisions, HIGH confidence)
- argparse subparser + positional arg interaction: Python standard library documented behavior (HIGH confidence)
