# Architecture Patterns

**Domain:** CLI tool — LeetCode solution documentation pipeline
**Researched:** 2026-03-17
**Scope:** Integration architecture for 4 planned features against existing v1.15.0 codebase

---

## Existing Architecture (Baseline)

The codebase has five clear layers. Understanding their boundaries is prerequisite to
placing the new features correctly.

```
┌─────────────────────────────────────────────────────┐
│  CLI Layer  (cli/)                                  │
│  args.py · workflows.py · input_handlers.py         │
│  batch.py                                           │
├─────────────────────────────────────────────────────┤
│  Core Logic Layer  (core/)                          │
│  scraper.py · verifier.py · generator.py            │
│  test_parser.py · timeout.py                        │
├─────────────────────────────────────────────────────┤
│  Language Support Layer  (languages/)               │
│  base.py · registry __init__.py · 13 impls          │
├─────────────────────────────────────────────────────┤
│  Configuration Layer  (config/)                     │
│  settings.py                                        │
├─────────────────────────────────────────────────────┤
│  Utilities Layer  (utils/)                          │
│  file_manager.py · git_ops.py · github_ops.py       │
│  vault_files.py · vault_readme.py · vault_search.py │
│  logger.py · prompts.py                             │
└─────────────────────────────────────────────────────┘
```

### Current Single-Problem Data Flow

```
main()
  │
  ├── startup_checks()               [input_handlers.py]
  │     └── validate_vault_repo()    [vault_files.py]
  │
  └── run_workflow()                 [workflows.py]
        │
        ├── get_leetcode_url()       [input_handlers.py]  ← INTERACTIVE PROMPT
        │
        ├── scrape_problem()         [scraper.py]         ← NETWORK CALL
        │     └── _make_request()    → LeetCode GraphQL API
        │           returns ProblemData
        │
        ├── get_solution_code()      [input_handlers.py]  ← INTERACTIVE PROMPT
        │
        ├── verify_solution()        [verifier.py]
        │     └── lang.run_test_case() [language impl]
        │           returns VerificationResult
        │
        ├── generate_documentation() [generator.py]
        │     └── Claude CLI subprocess
        │           returns GenerationResult
        │
        └── save_to_vault()          [workflows.py]
              ├── create_problem_folder()  [vault_files.py]
              ├── save_solution_file()     [vault_files.py]
              ├── save_markdown()          [vault_files.py]
              ├── git commit + push        [git_ops.py]
              └── create_pull_request()   [github_ops.py]
```

### Key Structural Facts (relevant to integration)

1. `run_workflow()` calls `get_leetcode_url()` and `get_solution_code()` from
   `input_handlers.py` — both are `input()`-based interactive prompts.

2. `scrape_problem()` in `scraper.py` is a pure function: takes URL + language,
   returns `ProblemData | None`. No side effects other than network. The slug is
   extracted internally via `get_problem_slug(url)`.

3. `verify_solution_with_progress()` in `workflows.py` returns `bool` —
   `True` if `syntax_valid` (not `all_passed`). Test failures already show a
   warning but do NOT halt execution if the user confirms via `logger.confirm()`.

4. `save_to_vault()` in `workflows.py` calls `check_problem_exists()` today but
   only uses the result for branch naming and label selection — it does NOT block
   on a pre-existing problem.

5. `args.py` uses argparse subcommands. The default command (no subcommand) has
   `--dry-run`, `--verbose`, and `--language`. Positional args do not exist today.

---

## Component Boundaries for the 4 Features

### Feature 1: Non-Interactive Mode (positional args)

**What changes:**
- `args.py` — add two optional positional arguments to the default parser
- `workflows.py` — `run_workflow()` must accept pre-resolved URL + solution code,
  bypassing `get_leetcode_url()` and `get_solution_code()` calls
- `main()` — detect non-interactive mode and skip the `while True` loop

**Exact integration point in `run_workflow()`:**

```python
# Today (interactive path):
url = get_leetcode_url(logger)          # blocks on input()
solution_code = get_solution_code(logger)  # blocks on input()

# After change (both paths):
url = args.url if args.url else get_leetcode_url(logger)
solution_code = (
    Path(args.solution_file).read_text()
    if args.solution_file
    else get_solution_code(logger)
)
```

The cleanest approach: pass `url` and `solution_code` as optional parameters
into `run_workflow()` rather than reading args inside the function. This keeps
the function testable and the arg-reading at the `main()` dispatch level.

**Data flow change:**

```
Before:  main() → run_workflow() → input_handlers.get_leetcode_url()
After:   main() resolves url/code from args OR input_handlers → passes into run_workflow()
```

**Post-condition for the loop:**
When both positional args are present and `--dry-run` is absent, skip the
`"Process another problem?"` confirm loop — exit after one run. The `while True`
loop in `main()` is gated by `logger.confirm()` today; checking
`args.url is not None` before entering the loop handles this cleanly.

**Files touched:** `args.py`, `workflows.py` (signature of `run_workflow()`, body of `main()`)

**Backward compatibility:** Both positional args must be `nargs='?'` with
`default=None`. Existing interactive behavior is fully preserved when omitted.

---

### Feature 2: Problem Caching

**What changes:**
- New module `src/algo_atlas/core/cache.py` — owns all cache logic
- `scraper.py` OR `workflows.py` — one call-site wraps `scrape_problem()` with
  cache read/write

**Recommended integration point:** `workflows.py::scrape_problem_with_progress()`.
Inserting cache logic here keeps `scraper.py` pure (no side effects added) and
puts the cache check at the same layer as progress display — the user sees
"Loading from cache..." vs. "Scraping from LeetCode..." consistently.

**Cache module responsibilities:**
```
cache.py
  get_cached_problem(slug: str) -> ProblemData | None
  save_cached_problem(slug: str, data: ProblemData) -> None
  clear_cache(slug: str | None) -> None     # None = clear all
  cache_path() -> Path                      # ~/.cache/algo-atlas/ or config-defined
```

**Data flow change:**

```
Before:  scrape_problem_with_progress() → scrape_problem() → LeetCode API

After:   scrape_problem_with_progress()
           → get_problem_slug(url)
           → get_cached_problem(slug)     # cache.py
               HIT  → return ProblemData immediately
               MISS → scrape_problem()   → LeetCode API
                      → save_cached_problem(slug, data)
                      → return ProblemData
```

**Cache key:** `problem.slug` (e.g. `two-sum`). The slug is already extracted in
`scraper.py::get_problem_slug()` — expose this as a public function so
`workflows.py` can call it before deciding to scrape.

**Serialization:** `ProblemData` is a dataclass. Serialize with `dataclasses.asdict()`
+ `json.dumps()`. Deserialize with `ProblemData(**json.loads(...))` with a shim for
nested list fields. Store in `~/.cache/algo-atlas/{slug}.json`.

**Config hook:** Add an optional `cache_path` to `LeetCodeSettings` in
`config/settings.py`. Default: platform `user_cache_dir`. This follows the
existing pattern of making paths config-overridable.

**Files touched:** New `core/cache.py`, `workflows.py` (wrap in
`scrape_problem_with_progress()`), optionally `config/settings.py` + `core/scraper.py`
(expose `get_problem_slug` already public, no change needed).

**Note:** `get_problem_slug()` is already public at module level in `scraper.py`.
No interface change needed.

---

### Feature 3: Partial Save on Test Failure

**What changes:**
- `workflows.py::verify_solution_with_progress()` — change return type and semantics
- `workflows.py::run_workflow()` — change how the verification result gates saving

**Current behavior:**
`verify_solution_with_progress()` returns `bool` (True = syntax valid, regardless
of test outcomes). If it returns `False`, `run_workflow()` asks "Continue despite
verification issues?" and exits if user declines.

The current code already distinguishes syntax failure from test failure:
```python
# workflows.py line 125
return result.syntax_valid   # True even when tests fail
```

This means tests failures already don't hard-block. The gap is: there is no
explicit "save with warning" path — the warning is just logged and the same
save flow runs silently.

**What partial save adds:** A clearly-stated, logged `[WARN] Saving with test
failures` message plus a warning annotation in the generated documentation or
vault entry so the user sees the partial state clearly later.

**Recommended approach — minimal change:**

Change `verify_solution_with_progress()` to return a richer result instead of
a bare bool:

```python
@dataclass
class VerificationSummary:
    syntax_valid: bool
    tests_passed: int
    tests_run: int
    all_passed: bool
```

Or simpler: return `(syntax_valid: bool, all_passed: bool)`. Then in
`run_workflow()`:

```python
syntax_ok, all_passed = verify_solution_with_progress(...)

if not syntax_ok:
    # Hard fail — syntax is broken, cannot document
    if not logger.confirm("Continue despite syntax error?", default=False):
        return False

if not all_passed:
    # Soft warn — save but flag
    logger.warning("Saving with test failures — docs will include warning")
    # Pass a flag into generate_docs_with_progress or build_readme_content
    # so the generated README includes a "tests did not all pass" notice
```

**Data flow change:**

```
Before:  verify_solution_with_progress() → bool
         run_workflow() branches on: if not bool → confirm or abort

After:   verify_solution_with_progress() → (syntax_valid: bool, all_passed: bool)
         run_workflow() branches on:
           syntax_valid=False → hard gate (syntax broken)
           all_passed=False   → soft warn, continue into generate + save
           both True          → normal path
```

**Optional enhancement:** Pass `tests_passed` and `tests_run` to
`build_readme_content()` in `generator.py` so the vault README can note
`N/M tests passed` at the top. This is a generator concern, not a verifier
concern.

**Files touched:** `workflows.py` only (signature change to
`verify_solution_with_progress()` and the branching logic in `run_workflow()`).
`verifier.py` already exposes `VerificationResult.all_passed` — no change needed there.

**Backward compatibility:** The existing interactive `logger.confirm()` for
syntax errors is preserved. The new behavior is strictly additive for the
test-failure case.

---

### Feature 4: --update Mode

**What changes:**
- `args.py` — add `--update` flag to the default parser
- `workflows.py` — new `run_update_workflow()` or conditional branch inside
  `run_workflow()` / `save_to_vault()`
- `vault_files.py` — `check_problem_exists()` already exists; need overwrite
  variants of `save_solution_file()` and `save_markdown()` (they already
  overwrite — `Path.write_text()` replaces content — so no file-op change needed)
- `git_ops.py` / `github_ops.py` — the vault git workflow must handle the case
  where the problem folder already exists (skip `create_problem_folder`, go
  straight to save + commit)

**How `--update` differs from the normal add flow:**

| Step | Normal add | --update |
|------|-----------|----------|
| Check problem exists | Warns + notes it | Requires it (fails if not found) |
| Create folder | Yes | No — folder already exists |
| Branch name | `add/123-two-sum` | `update/123-two-sum` |
| PR label | `new-solution` or `additional-solution` | `update` |
| README template | Fresh | Re-generate + overwrite |
| Solution file | Write new | Overwrite existing |

**Recommended implementation:** Add a boolean `update: bool = False` parameter to
`save_to_vault()`. Inside:

```python
if update:
    folder = check_problem_exists(vault_path, problem.number)
    if not folder:
        logger.error("Problem not found in vault. Use add flow for new problems.")
        return False
    branch_name = generate_branch_name(problem.number, problem.title, prefix="update")
else:
    # existing create_problem_folder path
```

`generate_branch_name()` in `file_manager.py` already takes problem number and
title — add an optional `prefix` parameter defaulting to `"add"`.

**Data flow change:**

```
Before:  save_to_vault()
           → check_problem_exists()  [informational only]
           → create_problem_folder()
           → save files
           → git: branch "add/N-title"
           → PR with label "new-solution" / "additional-solution"

After (--update):
         save_to_vault(update=True)
           → check_problem_exists()  [required — abort if None]
           → skip create_problem_folder()
           → save files (overwrite)
           → git: branch "update/N-title"
           → PR with label "update"
```

**Files touched:** `args.py` (add `--update` flag), `workflows.py` (pass
`update=args.update` into `save_to_vault()`), `utils/file_manager.py`
(`generate_branch_name()` prefix param + ensure `update` label exists in
`ensure_labels_exist()`).

---

## Component Boundary Summary

| Feature | Primary Layer | Files Added | Files Modified |
|---------|--------------|-------------|----------------|
| Non-interactive mode | CLI | none | `args.py`, `workflows.py` |
| Problem caching | Core | `core/cache.py` | `workflows.py`, optionally `config/settings.py` |
| Partial save | CLI/Core boundary | none | `workflows.py` |
| --update mode | CLI + Utils | none | `args.py`, `workflows.py`, `utils/file_manager.py` |

No changes to: language layer, test infrastructure, scraper internals, verifier internals.

---

## Build Order (Dependency Sequence)

The features are independent at the code level but share a logical ordering for
development and testing:

```
1. Non-interactive mode  (Feature 1)
   Reason: Unblocks faster iteration for testing Features 2–4.
   Once positional args exist, you can script test runs without interactive prompts.
   No dependencies on other features.

2. Partial save on test failure  (Feature 3)
   Reason: Pure change inside run_workflow() — self-contained, low risk.
   Depends on: nothing. Informed by: no interaction with caching or --update.

3. Problem caching  (Feature 2)
   Reason: Adds a new module. Benefits from non-interactive mode being in place
   so cache behavior can be verified in scripted test runs.
   Depends on: Feature 1 (operational convenience, not code dependency).

4. --update mode  (Feature 4)
   Reason: Most logic overlap with existing save_to_vault(). Build last because:
   (a) it requires vault entries to exist for testing — easier after Features 1–3
       have been run to populate the vault,
   (b) it touches file_manager.py which is shared with Feature 2's cache-path config.
   Code dependency: none. Operational dependency: vault must have entries to update.
```

**Parallel opportunity:** Features 2 and 3 can be built in parallel if two
branches are open simultaneously — they touch different call sites in `workflows.py`
(Feature 2 wraps `scrape_problem_with_progress()`, Feature 3 changes
`verify_solution_with_progress()` return value).

---

## Anti-Patterns to Avoid

### Anti-Pattern 1: Adding Cache Logic Inside scraper.py

**What:** Putting cache read/write inside `scrape_problem()` or `_make_request()`.
**Why bad:** `scraper.py` is a pure network module today. Adding filesystem I/O
couples it to a storage concern. Also makes it harder to bypass cache in tests
(you'd need to patch file operations instead of just skipping the cache wrapper).
**Instead:** Wrap at the `workflows.py::scrape_problem_with_progress()` level —
same visibility to the user, no coupling to the network layer.

### Anti-Pattern 2: Making --update a New Subcommand

**What:** `algo-atlas update <url> <file>` as a separate subcommand.
**Why bad:** Duplicates all the startup checks, scrape, verify, generate, and save
logic that already lives in `run_workflow()`. Creates two diverging code paths to
maintain.
**Instead:** `--update` flag on the default command. `save_to_vault()` gets a
boolean parameter. One code path, one maintenance surface.

### Anti-Pattern 3: Changing VerificationResult to Hard-Fail on Test Failures

**What:** Modifying `verifier.py::verify_solution()` or `VerificationResult` to
raise exceptions or return `False` when tests fail.
**Why bad:** `verifier.py` is consumed by both the CLI and tests directly. Making
it raise on test failure breaks test fixtures and the existing interactive path
where partial failures are already handled with a confirm prompt.
**Instead:** Verifier stays unchanged. Only `workflows.py` interprets the
`all_passed` field differently.

### Anti-Pattern 4: Blocking Non-Interactive Mode on Missing Positional Args

**What:** Using `required=True` on positional args, making the interactive path
impossible without them.
**Why bad:** PROJECT.md constraint: "All new flags/args must be optional; existing
interactive workflow must still work unchanged."
**Instead:** Both `url` and `solution_file` use `nargs='?'` with `default=None`.
Absence triggers the interactive path; presence skips it.

---

## Scalability Considerations

These features operate at single-problem or local-filesystem scale. The cache is
the only component with a growth characteristic.

| Concern | At 100 problems | At 1000 problems |
|---------|-----------------|------------------|
| Cache storage | ~100 JSON files, <1MB total | ~1000 files, ~10MB; flat dir is fine |
| Cache lookup | `os.path.exists(slug + ".json")` — O(1) | Same |
| Vault search after --update | `vault_search.py` scans all READMEs — acceptable | May feel slow; out of scope for this milestone |

No database, no indexing, no async needed for these 4 features.

---

## Sources

Analysis derived directly from codebase inspection:
- `src/algo_atlas/cli/args.py` (v1.15.0)
- `src/algo_atlas/cli/workflows.py` (v1.15.0)
- `src/algo_atlas/cli/input_handlers.py` (v1.15.0)
- `src/algo_atlas/core/scraper.py` (v1.15.0)
- `src/algo_atlas/core/verifier.py` (v1.15.0)
- `src/algo_atlas/utils/vault_files.py` (v1.15.0)
- `.planning/codebase/ARCHITECTURE.md` (2026-03-14 analysis)
- `.planning/codebase/STRUCTURE.md` (2026-03-14 analysis)
- `.planning/PROJECT.md` (2026-03-14, active requirements)

Confidence: HIGH — all claims derived from direct code inspection, not training data.
