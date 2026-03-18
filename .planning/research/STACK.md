# Technology Stack — Milestone Research

**Project:** AlgoAtlas CLI Improvements
**Researched:** 2026-03-17
**Scope:** Patterns and techniques for 4 specific additions to an existing Python/argparse CLI

---

## Feature 1: Non-Interactive Mode (Positional Args)

### Pattern: Optional Positional Args on the Root Parser

**Confidence: HIGH** — Standard argparse behavior, verified against codebase structure.

The current root parser in `args.py` uses subcommands (`status`, `search`, `batch`) dispatched via `args.command`. The default workflow runs when `args.command is None`. Adding positional args to the root parser will enable:

```
algo-atlas https://leetcode.com/problems/two-sum/ solution.py
```

**Approach: `nargs='?'` positional arguments on root parser**

```python
parser.add_argument(
    "url",
    nargs="?",
    default=None,
    help="LeetCode problem URL",
)
parser.add_argument(
    "solution_file",
    nargs="?",
    default=None,
    help="Path to solution file",
)
```

Both are optional (`nargs='?'`). When both are supplied, `run_workflow` receives them directly and skips `get_leetcode_url()` and `get_solution_code()`. When neither is supplied, the existing interactive prompts run unchanged.

**Why `nargs='?'` over a dedicated subcommand:**

A new `run` subcommand would require users to type `algo-atlas run URL file.py` instead of `algo-atlas URL file.py`. This defeats the one-liner goal. The root-level positional approach preserves the existing no-args interactive mode while enabling the scripted shorthand.

**Known argparse constraint:** Positional args on the root parser conflict with subparser matching when the first positional looks like a subcommand name. Since `url` is always a full URL (starts with `https://`) and `solution_file` is a file path, there is no ambiguity with the existing subcommand names (`status`, `search`, `batch`).

**Where to change:**
- `src/algo_atlas/cli/args.py` — add two `nargs='?'` positionals to root parser
- `src/algo_atlas/cli/workflows.py::run_workflow()` — accept `url: Optional[str]` and `solution_file: Optional[str]` parameters; call `get_leetcode_url(logger)` only when `url is None`, read file when `solution_file` is supplied
- `src/algo_atlas/cli/workflows.py::main()` — pass `args.url` and `args.solution_file` to `run_workflow`

**What NOT to do:**
- Do not add a `run` subcommand — it adds friction for the daily-use case
- Do not make positionals required — the constraint is backward compatibility; interactive mode must still work with bare `algo-atlas`
- Do not validate the URL in `args.py` via `type=` callable — the existing `validate_leetcode_url()` already handles this in `get_leetcode_url()` and `scrape_problem()`; duplicating it in argparse adds a second error path

**No new libraries needed.** Pure argparse.

---

## Feature 2: Problem Caching (Local File Cache)

### Pattern: Slug-keyed JSON files in XDG-compliant cache directory

**Confidence: HIGH** — Standard Python stdlib pattern; `json` and `pathlib` are already used in the codebase.

**Cache key:** Problem slug (e.g., `two-sum`), already extracted by `get_problem_slug()` in `scraper.py`. The slug is stable — LeetCode does not change slugs for existing problems.

**Cache location:**

```
~/.cache/algo-atlas/problems/{slug}.json
```

On Windows, `~/.cache/` maps to `C:\Users\{user}\.cache\` which is acceptable (no `LOCALAPPDATA` complexity needed). The existing settings system already uses `~/.config/algo-atlas/` for config, so `~/.cache/algo-atlas/` follows the same convention.

Do not store the cache in the vault repo — the vault is a separate git repo and cache files should not be committed. Do not use the project directory — the tool is installed as a package, not run from source.

**Cache format: serialized `ProblemData` as JSON**

`ProblemData` is a dataclass with `list[dict]`, `list[str]`, and scalar fields — all JSON-serializable. Use `dataclasses.asdict()` for serialization and reconstruct with `ProblemData(**data)` for deserialization.

```python
# write
import json, dataclasses
cache_path.write_text(json.dumps(dataclasses.asdict(problem)), encoding="utf-8")

# read
data = json.loads(cache_path.read_text(encoding="utf-8"))
problem = ProblemData(**data)
```

**Cache invalidation:** None by default. The cache is a permanent local store of immutable data (problem statements do not change). Add a `--no-cache` flag to bypass for the rare case when a problem is updated by LeetCode. Do not implement TTL-based expiry — LeetCode problem data is effectively immutable, and TTL adds complexity for no benefit in this use case.

**Cache module:** Create `src/algo_atlas/core/cache.py` with three functions:

```python
def get_cache_path(slug: str) -> Path: ...        # ~/.cache/algo-atlas/problems/{slug}.json
def load_cached_problem(slug: str) -> Optional[ProblemData]: ...
def save_cached_problem(problem: ProblemData) -> None: ...
```

**Where to change:**
- New file: `src/algo_atlas/core/cache.py`
- `src/algo_atlas/core/scraper.py::scrape_problem()` — wrap the `_make_request()` call: check cache first, write cache after successful scrape
- `src/algo_atlas/cli/args.py` — add `--no-cache` flag to root parser and batch parser

**What NOT to do:**
- Do not use `shelve` or `pickle` — JSON is human-readable and debuggable, and `ProblemData` is simple enough that JSON overhead is negligible
- Do not use `diskcache` or any third-party caching library — adds a dependency for a use case fully covered by stdlib
- Do not use `functools.lru_cache` — it's process-scoped memory caching, not persistent file caching
- Do not add a `cache_path` config key — the XDG cache dir is a sensible default and users should not need to configure it

**No new libraries needed.** `json`, `dataclasses`, `pathlib` — all already in stdlib/codebase.

---

## Feature 3: Partial Save on Test Failure

### Pattern: Decouple verification result from save decision via `--partial-save` flag

**Confidence: HIGH** — The change is contained to `run_workflow()` in `workflows.py`; no architectural changes needed.

**Current behavior (in `verify_solution_with_progress()`):**

```python
return result.syntax_valid   # returns False if any tests fail
```

The workflow then asks `logger.confirm("Continue despite verification issues?")` — an interactive prompt that blocks non-interactive use.

**Problem:** In non-interactive mode (new positional args), `logger.confirm()` has no one to answer it. A hard failure on test mismatches also discards docs for problems where the solution is correct but the test harness produces a false negative (edge case inputs, floating point, etc.).

**Approach:** Add `--partial-save` flag. When set:
1. Syntax failure still aborts (a solution that doesn't compile cannot be documented usefully)
2. Test failure emits a `logger.warning()` and continues — does not ask for confirmation, does not abort
3. The generated documentation gains a warning comment: `> **Note:** Some test cases failed. Verify solution manually.`

**Warning injection point:** In `generate_docs_with_progress()` or after it in `run_workflow()`. The cleanest approach is post-generation: if `partial_save=True` and tests failed, prepend a warning block to the `documentation` string before passing to `save_to_vault()`.

**`VerificationResult` already tracks test failures** — `result.all_passed` is the flag to check. No change to `verifier.py`.

**Where to change:**
- `src/algo_atlas/cli/args.py` — add `--partial-save` flag to root parser and batch parser
- `src/algo_atlas/cli/workflows.py::run_workflow()` — accept `partial_save: bool` parameter; when True, do not call `logger.confirm()` on test failure; continue to doc generation
- `src/algo_atlas/cli/workflows.py::main()` — pass `args.partial_save` to `run_workflow()`
- `src/algo_atlas/cli/batch.py` — propagate same `partial_save` parameter in batch workflow

**Interaction with non-interactive mode:** When positional args are supplied (non-interactive), `--partial-save` should be the user's explicit opt-in. Do not auto-enable partial save when positional args are supplied — that would silently change behavior. Let users combine flags explicitly: `algo-atlas URL file.py --partial-save`.

**What NOT to do:**
- Do not change the default behavior — interactive mode must still prompt and allow the user to abort on test failure
- Do not make `--partial-save` mean "skip verification entirely" — syntax check must always run
- Do not rename to `--force` — that name implies overriding safety checks broadly; `--partial-save` names what actually happens

**No new libraries needed.**

---

## Feature 4: --update Mode (Re-generate Existing Vault Entry)

### Pattern: Detect existing entry via `check_problem_exists()`, overwrite files in-place, reuse git workflow

**Confidence: HIGH** — `check_problem_exists()` already exists in `vault_files.py` and returns the existing folder `Path`. The save workflow already uses `exist_ok=True` on `mkdir()`.

**Current behavior:** When a problem folder already exists, `save_to_vault()` logs a note but proceeds to create a new branch (with the same name) — effectively an "alternative solution" PR. The `check_problem_exists()` call is already there but only used for labeling.

**--update approach:**

1. Detect existing entry via `check_problem_exists(vault_path, problem.number)` — already called in `save_to_vault()`
2. If `--update` and folder exists: write new docs to the existing folder path (overwrite `README.md`, optionally overwrite solution file)
3. Use the same git workflow: `create_and_checkout_branch()` → `stage_files()` → `commit_changes()` → `push_branch()` → `create_pull_request()`
4. Branch naming: same `generate_branch_name()` — git will error if branch already exists remotely; handle by appending `-update` suffix or timestamping

**Branch naming for update:** `generate_branch_name()` currently produces `add/{number}-{slug}`. For updates, use `update/{number}-{slug}` to distinguish from new-entry PRs. This avoids collision with any previously merged add branch.

**What happens if `--update` but problem does NOT exist:** Fall through to normal add flow — log an info message "Problem not in vault, running add workflow" and proceed normally. Do not error.

**What happens if no `--update` but problem DOES exist:** Current behavior preserved — log note, create add branch anyway (alternative solution).

**Where to change:**
- `src/algo_atlas/cli/args.py` — add `--update` flag to root parser (not batch — update is a targeted single-problem operation)
- `src/algo_atlas/cli/workflows.py::save_to_vault()` — accept `update: bool` parameter; when True and folder exists, write to existing path and use `update/` branch prefix
- `src/algo_atlas/cli/workflows.py::run_workflow()` — accept and thread `update: bool`
- `src/algo_atlas/cli/workflows.py::main()` — pass `args.update`
- `src/algo_atlas/utils/git_ops.py` or `file_manager.py` — `generate_branch_name()` should accept a mode parameter or a separate `generate_update_branch_name()` helper

**What NOT to do:**
- Do not delete and recreate the problem folder — in-place overwrite is safer and preserves any manually added files in the folder
- Do not auto-detect "this looks like an update" without `--update` — the user must opt in explicitly
- Do not support `--update` in batch mode for the first implementation — the interaction between per-item update detection and the batch error-continue logic adds complexity; defer

**No new libraries needed.**

---

## Summary: No New Dependencies

All 4 features are implementable with:
- stdlib: `json`, `dataclasses`, `pathlib` (already used)
- existing: `argparse` (already used), `requests` (already used)
- existing abstractions: `check_problem_exists()`, `generate_branch_name()`, `VerificationResult`, `ProblemData`

| Feature | New Files | Modified Files | New Libraries |
|---------|-----------|----------------|---------------|
| Non-interactive mode | none | `args.py`, `workflows.py` | none |
| Problem caching | `core/cache.py` | `scraper.py`, `args.py` | none |
| Partial save | none | `args.py`, `workflows.py`, `batch.py` | none |
| --update mode | none | `args.py`, `workflows.py`, `git_ops.py` or `file_manager.py` | none |

---

## Alternatives Considered

| Category | Recommended | Alternative | Why Not |
|----------|-------------|-------------|---------|
| Cache storage | JSON files (`~/.cache/algo-atlas/`) | `diskcache` library | No dependency needed; `ProblemData` is flat enough for stdlib JSON |
| Cache storage | JSON files | `shelve` / `pickle` | Not human-readable; pickle is a security risk on untrusted data |
| Cache invalidation | `--no-cache` flag only | TTL-based expiry | LeetCode problem content is immutable; TTL adds complexity for no real benefit |
| Non-interactive trigger | Positional args on root parser | `algo-atlas run URL file.py` subcommand | Subcommand adds word-count friction to daily-use one-liner |
| Non-interactive trigger | Positional args on root parser | `--url` and `--file` named flags | Named flags require `--` typing; positional is cleaner for a two-argument workflow |
| Update branch naming | `update/{number}-{slug}` | Reuse `add/{number}-{slug}` | Add-branch names may already exist remotely from original PR; collision risk |
| Partial save trigger | `--partial-save` flag | Auto-enable in non-interactive mode | Silent behavior changes are surprising; explicit opt-in is safer |

---

## Sources

- Codebase analysis: `src/algo_atlas/cli/args.py`, `workflows.py`, `input_handlers.py`, `core/scraper.py`, `config/settings.py`, `utils/vault_files.py` (read 2026-03-17)
- Python `argparse` docs: `nargs='?'` for optional positionals — HIGH confidence (stdlib)
- `dataclasses.asdict()` + `json` round-trip for flat dataclasses — HIGH confidence (stdlib)
- XDG cache dir convention (`~/.cache/{app}/`) — MEDIUM confidence (convention, not enforced on Windows, but consistent with existing `~/.config/algo-atlas/` pattern in this codebase)
