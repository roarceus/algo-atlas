# Phase 1: Non-Interactive Mode - Research

**Researched:** 2026-03-23
**Domain:** Python argparse, CLI argument plumbing, prompt suppression
**Confidence:** HIGH

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- **D-01:** In non-interactive mode (both positional args supplied), all `confirm()` prompts
  are suppressed. Any failure auto-exits with an error message — no confirmation requested.
  Specifically: syntax error → print error + exit; documentation generation failure →
  print error + exit. There is no auto-continue fallback.

- **D-02:** When `run_workflow()` returns `False` in non-interactive mode, `main()` must
  call `sys.exit(1)`. This makes the tool composable in shell scripts and CI pipelines
  (`algo-atlas <url> <file> && do_next_thing`). Interactive mode exit code behavior is
  unchanged.

- **D-03:** When only the URL is supplied (`algo-atlas <url>`), the solution input prompt
  is identical to the current interactive prompt — "Paste a file path or paste code
  directly, then enter END". No simplification. This is the existing `get_solution_code()`
  behavior and requires no change.

- **D-04:** No auto-detection of language from file extension — deferred to v2. Language
  resolution in non-interactive mode follows the existing priority: `--language` flag >
  config setting > default ("python3").

- **D-05:** When both positional args are supplied, the "Process another problem?" loop is
  suppressed — tool exits after one problem (CLI-03). Interactive loop is unchanged when
  no positional args are given (CLI-04).

### Claude's Discretion

- Argparse structural approach (how to add `nargs='?'` positionals alongside existing
  subparsers without breaking `batch`, `search`, `status`) — planner decides.
- How to thread "non-interactive mode" signal through `run_workflow()` to suppress
  `confirm()` calls — planner decides the implementation pattern (flag parameter vs.
  restructured function).

### Deferred Ideas (OUT OF SCOPE)

None — discussion stayed within phase scope.
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| CLI-01 | User can pass URL and solution file as positional args (`algo-atlas <url> <file>`) to run end-to-end without any interactive prompts | `nargs='?'` on root parser; `run_workflow()` gets `non_interactive=True`; both `confirm()` calls suppressed |
| CLI-02 | User can pass only URL as positional arg (`algo-atlas <url>`) to skip the URL prompt while still being prompted for solution code | URL positional pre-supplied to `run_workflow()`; `get_solution_code()` unchanged |
| CLI-03 | When positional args are provided, the tool exits after processing one problem (no "process another?" loop) | `main()` detects `args.url is not None` and skips the `while True` loop |
| CLI-04 | Existing interactive mode (`algo-atlas` with no args) continues to work unchanged with no behavior regression | Both positionals default to `None`; all existing code paths unchanged when `None` |
| CLI-05 | All existing subcommands (`batch`, `search`, `status`) continue to work correctly alongside root-level positional args | `nargs='?'` with `default=None` on root parser; subparser dispatch happens before positional consumption |
</phase_requirements>

---

## Summary

This phase is entirely internal to the CLI layer. It adds two optional positional
arguments (`url` and `file`) to the root argparse parser and threads those values
through to `run_workflow()` to bypass interactive prompts. No new libraries are needed;
everything uses Python's stdlib `argparse` and the existing codebase.

The core challenge is that argparse with mixed positional arguments and subparsers has a
known ambiguity hazard: if argparse tries to consume a subcommand name (e.g., `batch`)
as a positional `url`, subcommand dispatch breaks. The safe resolution is `nargs='?'`
with `default=None` on both positionals — argparse only assigns them when the token
isn't claimed by a subparser. Verified in practice: the existing `search` subcommand
already uses `nargs='?'` on its own `query` positional, confirming this pattern works in
the project.

The second concern is prompt suppression. `run_workflow()` currently has two
`logger.confirm()` calls (verification failure, and doc-generation failure). These must
become no-ops (auto-fail/exit) in non-interactive mode. The cleanest pattern — and the
one that minimises diff surface — is a single `non_interactive: bool = False` parameter
on `run_workflow()`, checked at each confirm site.

**Primary recommendation:** Add `nargs='?'` `url` and `file` positionals to the root
parser; pass them into `run_workflow(url=..., file=...)`; add `non_interactive` flag to
`run_workflow()` to suppress confirms; bypass the `while True` loop in `main()` when
`args.url is not None`; call `sys.exit(1)` on `False` return in non-interactive mode.

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `argparse` | stdlib | Argument parsing | Already used; no new dependency |
| `sys` | stdlib | `sys.exit(1)` | Already imported in `workflows.py` |
| `pathlib.Path` | stdlib | File path resolution | Already used in `input_handlers.py` |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `pytest` | >=7.4.0 | Unit tests for new arg/workflow paths | Required by project dev tooling |
| `unittest.mock.patch` | stdlib | Patching `sys.argv` in CLI tests | Already used in `test_cli.py` |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `nargs='?'` positionals on root | Subcommand `add` with its own positionals | Subcommand approach breaks the zero-args interactive mode and changes the UX; `nargs='?'` preserves all existing behaviour |
| `non_interactive` bool param | Separate `run_workflow_non_interactive()` function | Duplication; single param is less diff surface and easier to test |
| `non_interactive` bool param | Passing `None`/value presence as implicit signal | Implicit detection is fragile; explicit bool is clearer and matches project conventions |

**Installation:** No new packages required.

---

## Architecture Patterns

### Relevant Project Structure

```
src/algo_atlas/
├── cli/
│   ├── args.py            # parse_args() — add url + file positionals here
│   ├── input_handlers.py  # get_leetcode_url(), get_solution_code() — bypassed when args supplied
│   └── workflows.py       # run_workflow(), main() — primary change surface
└── ...
tests/
└── test_cli.py            # TestParseArgs class — extend with new positional tests
```

### Pattern 1: nargs='?' Positionals on Root Parser

**What:** Add `url` and `file` as optional positionals to the root parser, both with
`nargs='?'` and `default=None`. This is the same pattern already used for `search`'s
`query` arg, adapted for the root parser.

**When to use:** Whenever an argument must be optional but positional (i.e., no flag
prefix), and must coexist with subparsers.

**Critical argparse behaviour verified from source code:**
- `nargs='?'` means: consume one token if available and it doesn't match a subcommand,
  else use `default`.
- Subparsers are checked before root positionals when tokens are ambiguous — so
  `algo-atlas batch batch.txt` will correctly dispatch `batch` as the subcommand, not
  assign it to `url`.
- `algo-atlas status`, `algo-atlas search foo`, `algo-atlas batch file.txt` are all
  unaffected.

```python
# Source: src/algo_atlas/cli/args.py — to be added after existing root flags
parser.add_argument(
    "url",
    nargs="?",
    default=None,
    help="LeetCode problem URL (optional; skips URL prompt when supplied)",
)
parser.add_argument(
    "file",
    nargs="?",
    default=None,
    help="Path to solution file (optional; skips solution prompt when supplied)",
)
```

### Pattern 2: non_interactive Parameter on run_workflow()

**What:** Add `non_interactive: bool = False` to `run_workflow()`. When `True`, replace
each `logger.confirm()` check with an unconditional `return False` (or `sys.exit(1)`
via `main()`).

**When to use:** Any time the workflow must behave differently in scripted vs. human
context.

**Existing confirm() sites in run_workflow() (lines 399 and 408):**

```python
# CURRENT (line 399) — verification failure
if not logger.confirm("Continue despite verification issues?", default=False):
    return False

# CURRENT (line 408) — doc generation failure
if not logger.confirm("Save without documentation?", default=False):
    return False
```

In non-interactive mode both becomes unconditional `return False` (D-01 locks this).

### Pattern 3: Pre-supplying url/file to run_workflow()

**What:** `run_workflow()` receives the pre-parsed `url` and `file` values and passes
them to `get_leetcode_url()` / `get_solution_code()` as bypass values, or branches
before calling those functions.

**Simplest approach (minimum diff):** Add `url: Optional[str] = None` and
`file: Optional[str] = None` parameters. At the top of `run_workflow()`:

```python
# Get URL — skip prompt if pre-supplied
if url is None:
    url = get_leetcode_url(logger)
if not url:
    return False

# ... scrape ...

# Get solution code — skip prompt if file pre-supplied
if file is None:
    solution_code = get_solution_code(logger)
else:
    # Reuse existing file-read logic from get_solution_code()
    path = Path(file)
    if not path.exists():
        logger.error(f"File not found: {path}")
        return False
    try:
        solution_code = path.read_text(encoding="utf-8")
        logger.success(f"Loaded from: {path}")
    except Exception as e:
        logger.error(f"Failed to read file: {e}")
        return False
```

Note: The file-reading logic is duplicated from `get_solution_code()`. To avoid
duplication the planner may choose to extract a `_read_solution_file(path)` helper, but
this is at discretion.

### Pattern 4: main() Loop Bypass + sys.exit(1)

**What:** In `main()`, detect non-interactive invocation from `args.url is not None`
and skip the `while True` loop, replacing it with a single call plus exit code.

```python
# Non-interactive: both args supplied (or just URL — CLI-02 still single-shot)
if args.url is not None:
    success = run_workflow(
        logger, vault_path,
        dry_run=args.dry_run,
        language=language,
        url=args.url,
        file=args.file,
        non_interactive=True,
    )
    if not success:
        sys.exit(1)
    logger.blank()
    logger.info("Goodbye!")
    return

# Interactive: existing while True loop unchanged
while True:
    ...
```

Note on CLI-02 (url-only invocation): When `args.url is not None` but `args.file is
None`, `non_interactive` should still be `True` for the loop-bypass behaviour (D-05),
but `run_workflow()` will call `get_solution_code()` interactively. The confirms ARE
suppressed even in this case per D-01 (decision is "both positionals supplied →
non-interactive"; however D-03 only governs the file prompt, not the confirm calls).

**Clarification on non_interactive scope:** `non_interactive=True` should be set
whenever `args.url is not None`, even if `args.file is None`. This suppresses the
loop (D-05) and the confirms (D-01). The solution code prompt still fires interactively
when file is None (D-03).

### Anti-Patterns to Avoid

- **Consuming subcommand tokens as positionals:** If positionals are added as
  `nargs='*'` or without `nargs='?'`, argparse may greedily consume subcommand names
  (`batch`, `search`, `status`) as the `url` value — breaking CLI-05. Always use
  `nargs='?'`.
- **Detecting non-interactive mode from `url is not None and file is not None`:** The
  loop bypass and confirm suppression must also apply when only `url` is given (to
  prevent "Process another?" after completing with a URL-only invocation). Use
  `url is not None` as the gating condition throughout.
- **Calling sys.exit(1) inside run_workflow():** Keep `sys.exit` in `main()` only.
  `run_workflow()` returns `bool`; callers decide how to handle `False`. This preserves
  testability and matches the existing pattern used for startup check failures.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Optional positional args | Custom pre-processing of `sys.argv` | `argparse nargs='?'` | argparse handles subparser conflict resolution; manual parsing replicates this poorly |
| File reading in non-interactive mode | New file-reader utility | Re-use `Path.read_text()` inline, same as `get_solution_code()` | No abstraction needed; two call sites max |

**Key insight:** This phase touches exactly three functions (`parse_args`, `run_workflow`,
`main`). Staying within those three functions keeps the diff minimal and the review easy.

---

## Common Pitfalls

### Pitfall 1: argparse Positional + Subparser Ambiguity

**What goes wrong:** Adding a positional `url` to the root parser without `nargs='?'`
causes argparse to consume subcommand names as the URL value. `algo-atlas batch
batch.txt` parses `batch` as `url` and `batch.txt` as `file`, breaking batch dispatch.

**Why it happens:** Without `nargs='?'`, argparse treats the first bare token as the
positional value, regardless of whether it matches a subcommand.

**How to avoid:** Use `nargs='?'` and `default=None`. Argparse gives subparsers priority
over optional positionals.

**Warning signs:** `test_batch_command` and `test_search_command` in `test_cli.py`
fail with `args.command == None` after the change.

### Pitfall 2: Forgetting the url-only (CLI-02) Non-Interactive Path

**What goes wrong:** Gating non-interactive mode on `args.url is not None and args.file
is not None` causes `algo-atlas <url>` (URL-only) to re-enter the `while True` loop and
ask "Process another?" after the user enters their solution.

**Why it happens:** The loop bypass condition was tied to both args being present.

**How to avoid:** Gate the single-shot path on `args.url is not None` alone.

**Warning signs:** Manual test of `algo-atlas https://leetcode.com/problems/two-sum/`
prompts "Process another?" after completion.

### Pitfall 3: sys.exit(1) Inside run_workflow()

**What goes wrong:** Calling `sys.exit(1)` inside `run_workflow()` makes the function
untestable with `pytest` (raises `SystemExit` unexpectedly in tests), and breaks batch
mode if `run_workflow()` is ever called from `run_batch()`.

**Why it happens:** It seems convenient to exit immediately at the failure point.

**How to avoid:** `run_workflow()` returns `bool`. Only `main()` calls `sys.exit(1)`.

**Warning signs:** Tests for `run_workflow()` start raising `SystemExit`.

### Pitfall 4: Confirming Prompts Still Firing in Non-Interactive Mode

**What goes wrong:** A `logger.confirm()` fires during an automated run, causing the
process to hang waiting for stdin input in a CI pipeline or script.

**Why it happens:** One of the two confirm sites in `run_workflow()` was missed during
the edit.

**How to avoid:** Search `workflows.py` for all `confirm(` occurrences before
submitting. Confirm count = 2 (verification failure, doc failure) — both must be guarded.

**Warning signs:** `algo-atlas <url> <file>` hangs after a syntax error instead of
printing and exiting.

### Pitfall 5: flake8 Unused Import After Refactor

**What goes wrong:** If `get_leetcode_url` or `get_solution_code` are moved out of the
`from algo_atlas.cli.input_handlers import ...` block inside `run_workflow()`, the
import remains but becomes unused, causing CI failure.

**Why it happens:** Imports inside `run_workflow()` are local; easy to miss when
refactoring.

**How to avoid:** Run `flake8 src/` before committing. Remove any import no longer
referenced in its scope.

---

## Code Examples

### Verified Argparse Pattern: nargs='?' on Root Parser with Subparsers

From `args.py` (existing `search` subcommand, confirms `nargs='?'` works in this
project):

```python
# Source: src/algo_atlas/cli/args.py lines 50-55
search_parser.add_argument(
    "query",
    nargs="?",
    default=None,
    help="Search query (problem number or keyword in title)",
)
```

The same pattern on the root parser is the correct extension.

### Verified Pattern: sys.exit(1) in main() for Failure

From `workflows.py` (existing startup check failure path):

```python
# Source: src/algo_atlas/cli/workflows.py lines 617-619
if not checks_passed:
    logger.error("Startup checks failed. Please fix issues above.")
    sys.exit(1)
```

Same pattern applies to non-interactive `run_workflow()` returning `False`.

### Verified Pattern: Path.read_text() for File Loading

From `input_handlers.py` (existing file-path branch in `get_solution_code()`):

```python
# Source: src/algo_atlas/cli/input_handlers.py lines 113-119
try:
    code = path.read_text(encoding="utf-8")
    logger.success(f"Loaded from: {path}")
    return code
except Exception as e:
    logger.error(f"Failed to read file: {e}")
    return None
```

Inline this directly in `run_workflow()` for the non-interactive file path.

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Interactive-only CLI | Optional positional args bypass prompts | This phase | One-liner usage for daily scripting |

No deprecated patterns involved. This phase uses only stable stdlib APIs.

---

## Open Questions

1. **Confirm suppression for URL-only invocation (CLI-02)**
   - What we know: D-01 says "all confirm() prompts suppressed" in non-interactive mode;
     D-03 only governs the solution-code prompt.
   - What's unclear: Whether "non-interactive mode" in D-01 means "both args supplied"
     or "any positional supplied".
   - Recommendation: Treat `args.url is not None` as "non-interactive" for both loop
     bypass and confirm suppression. This is the safer interpretation (no hanging on
     CI), and URL-only invocation is semi-scripted anyway.

---

## Environment Availability

Step 2.6: SKIPPED — this phase is purely code/config changes. All functionality is
within Python stdlib (`argparse`, `sys`, `pathlib`) and the existing project source.
No new external tools, runtimes, or services are required.

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 7.4.0+ |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]` |
| Quick run command | `pytest tests/test_cli.py -x -q` |
| Full suite command | `pytest tests/ -v --cov=algo_atlas --cov-report=term-missing` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| CLI-01 | `parse_args()` returns `args.url` and `args.file` when both supplied | unit | `pytest tests/test_cli.py::TestParseArgs -x` | Wave 0: add tests |
| CLI-01 | `run_workflow()` with `url` + `file` + `non_interactive=True` skips all prompts | unit | `pytest tests/test_cli.py::TestRunWorkflowNonInteractive -x` | Wave 0: create class |
| CLI-02 | `parse_args()` returns `args.url` set + `args.file=None` when only URL given | unit | `pytest tests/test_cli.py::TestParseArgs -x` | Wave 0: add tests |
| CLI-03 | `main()` does not loop when `args.url is not None` | unit (mock) | `pytest tests/test_cli.py::TestMainNonInteractive -x` | Wave 0: create class |
| CLI-04 | `parse_args()` with no args: `args.url=None`, `args.file=None` | unit | `pytest tests/test_cli.py::TestParseArgs::test_no_args -x` | ✅ (extend) |
| CLI-04 | `main()` still enters `while True` when no positional args given | unit (mock) | `pytest tests/test_cli.py::TestMainInteractive -x` | Wave 0: create class |
| CLI-05 | `parse_args()` with `batch batch.txt` still sets `command=batch` | unit | `pytest tests/test_cli.py::TestParseArgs::test_batch_command -x` | ✅ (no change needed) |
| CLI-05 | `parse_args()` with `search foo` still sets `command=search` | unit | `pytest tests/test_cli.py::TestParseArgs::test_search_command -x` | ✅ (no change needed) |
| CLI-05 | `parse_args()` with `status` still sets `command=status` | unit | `pytest tests/test_cli.py::TestParseArgs -x` | Wave 0: add test |
| D-02 | `main()` calls `sys.exit(1)` when `run_workflow()` returns `False` in non-interactive mode | unit (mock) | `pytest tests/test_cli.py::TestMainNonInteractive -x` | Wave 0: create class |

### Sampling Rate

- **Per task commit:** `pytest tests/test_cli.py -x -q`
- **Per wave merge:** `pytest tests/ -v --cov=algo_atlas --cov-report=term-missing`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps

- [ ] `tests/test_cli.py` — add to `TestParseArgs`: `test_url_positional`, `test_url_and_file_positionals`, `test_status_command`, `test_url_does_not_consume_batch`
- [ ] `tests/test_cli.py` — create `TestRunWorkflowNonInteractive` class covering prompt suppression and file pre-supply
- [ ] `tests/test_cli.py` — create `TestMainNonInteractive` class covering single-shot execution and `sys.exit(1)` on failure
- [ ] `tests/test_cli.py` — create `TestMainInteractive` class verifying loop still fires when no positionals given

No new framework or fixture infrastructure needed — `test_cli.py` already has
`unittest.mock.patch` and `pytest` infrastructure in place.

---

## Sources

### Primary (HIGH confidence)

- Direct source code inspection — `src/algo_atlas/cli/args.py` (parse_args structure)
- Direct source code inspection — `src/algo_atlas/cli/workflows.py` (run_workflow, main)
- Direct source code inspection — `src/algo_atlas/cli/input_handlers.py` (get_leetcode_url, get_solution_code)
- Direct source code inspection — `tests/test_cli.py` (existing test structure and patterns)
- Python stdlib docs — `argparse` `nargs='?'` behaviour with subparsers (well-established, no version concerns)

### Secondary (MEDIUM confidence)

- CONTEXT.md locked decisions (D-01 through D-05) — user-specified constraints

### Tertiary (LOW confidence)

None.

---

## Metadata

**Confidence breakdown:**

- Standard stack: HIGH — pure stdlib, no new dependencies, verified from existing codebase
- Architecture: HIGH — changes are additive and confined to three already-read functions
- Pitfalls: HIGH — sourced from direct code inspection and known argparse behaviour

**Research date:** 2026-03-23
**Valid until:** 2026-04-23 (argparse stdlib is stable; no expiry concern)
