# Phase 2: Partial Save — Research

**Researched:** 2026-03-30
**Domain:** Python CLI flag extension, dataclass mutation, workflow control flow, markdown post-processing
**Confidence:** HIGH

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** The "N/M test cases passed" note is a **top banner** prepended before all
  Claude-generated content in the README. Format:
  ```
  > ⚠️ **Partial Save** — N/M test cases passed. Solution may be incomplete.
  ```
  This is added by `build_readme_content()` (post-processing), NOT injected into
  Claude's prompt. The banner must be the very first line of the saved markdown so it
  cannot be missed when the file is opened.

### Claude's Discretion
- How to pass `VerificationResult` (with `tests_passed`/`tests_run`) from
  `run_workflow()` through to `build_readme_content()` — planner decides the
  signature change or intermediate data structure.
- Whether to change `verify_solution_with_progress()` return type or add a separate
  check in `run_workflow()` for test failures — planner decides.
- How to extend `BatchResult` to represent the three outcome states (full success,
  partial save, full failure) — enum vs additional bool field is planner's choice.
- Warning appearance in terminal (what "prominent" means) — planner decides; at
  minimum a `logger.warning()` call with clear text, but can be more if the logger
  supports it.
- Whether `--partial-save` attaches to the root parser, the batch subparser, or both
  — planner decides based on argparse structure established in Phase 1.
- Exit code behavior in non-interactive + `--partial-save` mode — planner decides
  (reasonable default: exit 0 when docs are saved, even if partial).

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope.
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| SAVE-01 | User can opt into partial save with `--partial-save` flag; without this flag, test failures continue to hard-fail as before | `args.py` argparse structure; `--dry-run` root-level placement precedent |
| SAVE-02 | When `--partial-save` is active and tests fail, docs are saved and a prominent warning is shown in terminal output | `verify_solution_with_progress()` currently returns `result.syntax_valid` (True on test failure); `logger.warning()` is the correct escalation point |
| SAVE-03 | Generated documentation includes an explicit note showing "N/M test cases passed" when saved under partial-save conditions | `build_readme_content()` signature extension; `VerificationResult.tests_passed`/`tests_run` fields already available |
| SAVE-04 | Syntax errors always cause hard failure regardless of `--partial-save` | `VerificationResult.syntax_valid` is the correct discriminator; check before partial-save branch |
| SAVE-05 | Batch processing summary report distinguishes between full success, partial save (tests failed), and full failure | `BatchResult` dataclass extension; `display_batch_summary()` bucket logic |
</phase_requirements>

---

## Summary

Phase 2 is a pure code-change phase with no new external dependencies. All the data needed to implement partial save already exists inside `VerificationResult` — the fields `syntax_valid`, `tests_passed`, and `tests_run` are present and populated. The central problem is that `verify_solution_with_progress()` currently discards most of this information by returning only `result.syntax_valid` (a `bool`), collapsing the distinction between syntax failure and test failure.

The phase has two natural halves. The first half is in `workflows.py`: change `verify_solution_with_progress()` to return the full `VerificationResult` instead of a plain bool, update `run_workflow()` to branch on `syntax_valid` vs `all_passed` separately, thread `partial_save` flag and verification counts through to `build_readme_content()`, and add the banner prepend. The second half is in `batch.py`: teach `process_batch_item()` the same syntax-vs-test-failure distinction, extend `BatchResult` with a `partial_save: bool` field, and update `display_batch_summary()` to show a third bucket.

The CONTEXT.md decision that the banner is prepended by `build_readme_content()` (not injected into Claude's prompt) is the most consequential locked decision: it means the signature of `build_readme_content()` must change to accept optional test counts, and the call sites in `generate_docs_with_progress()` (for full success) and the new partial-save path (for partial) must pass those counts in.

**Primary recommendation:** Extend `verify_solution_with_progress()` to return `VerificationResult` directly; thread it through `run_workflow()` and `process_batch_item()`; add `partial_save: bool = False` to `BatchResult`; extend `build_readme_content()` with `tests_passed`/`tests_run` Optional parameters defaulting to `None` (no banner for full success or dry run).

---

## Standard Stack

No new libraries are needed. This phase uses only what is already installed.

### Core (already present)
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python stdlib `dataclasses` | 3.10+ | `BatchResult`, `VerificationResult` fields | Already used throughout |
| Python stdlib `argparse` | 3.10+ | `--partial-save` flag | Already used in `args.py` |
| `rich` | >=13.0.0 | Terminal warning output via `logger.warning()` | Already used; provides bold yellow styled output |

### No Installation Required
```bash
# No new packages — all dependencies already present in requirements.txt
```

---

## Architecture Patterns

### Recommended Change Surface (minimal diff, hot-zone aware)

```
src/algo_atlas/
├── cli/
│   ├── args.py                  # Add --partial-save flag (root + batch parsers)
│   ├── workflows.py             # Change verify_solution_with_progress return type;
│   │                            # update run_workflow() control flow;
│   │                            # update generate_docs_with_progress() to pass counts
│   └── batch.py                 # Add BatchResult.partial_save field;
│                                # update process_batch_item() + display_batch_summary()
└── core/
    └── generator.py             # Extend build_readme_content() signature
```

`verifier.py` — NO changes needed. `VerificationResult` already has all required fields.

### Pattern 1: Return `VerificationResult` from `verify_solution_with_progress()`

The current signature returns `bool`. Change it to return `VerificationResult`:

```python
# Before (workflows.py line 82)
def verify_solution_with_progress(...) -> bool:
    ...
    return result.syntax_valid  # loses test pass/fail info

# After
def verify_solution_with_progress(...) -> "VerificationResult":
    ...
    return result  # caller can inspect .syntax_valid, .tests_passed, .tests_run, .all_passed
```

This is a breaking change for `batch.py` callers, which also call `verify_solution_with_progress()` at line 215. Both call sites must be updated together in the same commit.

### Pattern 2: Control flow split in `run_workflow()`

The current logic has one verification gate. After the change, two distinct gates are needed:

```python
# Pseudocode for updated run_workflow()
verification = verify_solution_with_progress(logger, solution_code, problem, language=language)

if not verification.syntax_valid:
    # ALWAYS hard-abort — --partial-save does not apply to syntax errors (SAVE-04)
    if non_interactive:
        return False
    if not logger.confirm("Continue despite syntax errors?", default=False):
        return False

elif not verification.all_passed and verification.tests_run > 0:
    # Test failure — apply --partial-save logic
    if not partial_save:
        # New default: hard-abort on test failure (SAVE-01 — current behavior was wrong)
        if non_interactive:
            return False
        if not logger.confirm("Continue despite test failures?", default=False):
            return False
    else:
        # --partial-save active: continue, emit warning, remember counts for banner
        logger.warning(
            f"Partial save: {verification.tests_passed}/{verification.tests_run} tests passed"
        )
```

### Pattern 3: Thread counts through `generate_docs_with_progress()`

`build_readme_content()` is called inside `generate_docs_with_progress()`. To add the banner, the counts must flow from `run_workflow()` to `build_readme_content()`. Two viable approaches:

**Option A — Add optional params to `generate_docs_with_progress()`:**
```python
def generate_docs_with_progress(
    logger,
    problem: ProblemData,
    solution_code: str,
    tests_passed: Optional[int] = None,
    tests_run: Optional[int] = None,
) -> Optional[str]:
    ...
    return build_readme_content(problem, result.content, tests_passed, tests_run)
```

**Option B — Call `build_readme_content()` separately in `run_workflow()`:**
Generate raw docs via a helper, then call `build_readme_content()` in `run_workflow()` where the counts are known.

Option A requires fewer function signature changes at the `run_workflow()` call site and matches the existing pattern where `generate_docs_with_progress()` assembles the final README. Recommended.

### Pattern 4: `build_readme_content()` banner prepend

```python
# generator.py
def build_readme_content(
    problem: ProblemData,
    documentation: str,
    tests_passed: Optional[int] = None,
    tests_run: Optional[int] = None,
) -> str:
    # Optional banner — only when counts are explicitly provided
    banner = ""
    if tests_passed is not None and tests_run is not None:
        banner = (
            f"> \u26a0\ufe0f **Partial Save** \u2014 "
            f"{tests_passed}/{tests_run} test cases passed. "
            f"Solution may be incomplete.\n\n"
        )

    # Existing header assembly...
    if documentation.startswith("#"):
        return banner + documentation

    return banner + header + documentation
```

The Unicode escapes (`\u26a0\ufe0f` = warning sign emoji, `\u2014` = em dash) avoid any source-file encoding concerns on Windows.

### Pattern 5: `BatchResult` third-state extension

```python
@dataclass
class BatchResult:
    url: str
    success: bool
    problem_title: Optional[str] = None
    error: Optional[str] = None
    partial_save: bool = False  # New field — True when tests failed but docs saved
```

No existing callers break because `partial_save=False` is the default.

In `display_batch_summary()`, add a third bucket:

```python
successful = [r for r in results if r.success and not r.partial_save]
partial = [r for r in results if r.success and r.partial_save]
failed = [r for r in results if not r.success]
```

Display partial saves between successful and failed with `logger.warning()` styling.

### Pattern 6: `--partial-save` flag placement

Following the `--dry-run` precedent (root-level flag, also duplicated on the batch subparser), add `--partial-save` to both the root parser and the batch subparser in `args.py`.

```python
# Root parser (line ~57 in args.py, after --verbose)
parser.add_argument(
    "--partial-save",
    action="store_true",
    help="Save docs to vault even when test cases fail, with a warning",
)

# Batch subparser (after --continue-on-error)
batch_parser.add_argument(
    "--partial-save",
    action="store_true",
    help="Save docs to vault even when test cases fail, with a warning",
)
```

The `partial_save` value is passed through `run_workflow()` and `process_batch_item()` as a new keyword argument.

### Anti-Patterns to Avoid

- **Injecting banner into Claude's prompt:** CONTEXT.md D-01 explicitly forbids this. The banner is always post-processing.
- **Mutating `VerificationResult` fields outside `verifier.py`:** treat `VerificationResult` as read-only in `workflows.py` and `batch.py`.
- **Adding partial-save logic inside `verify_solution_with_progress()`:** the function's job is to return results, not make save decisions. Keep that logic in `run_workflow()` and `process_batch_item()`.
- **Changing `VerificationResult` fields or `verify_solution()` in `verifier.py`:** no changes to `verifier.py` are needed; avoid touching it to reduce diff surface in this hot zone.
- **Using `logger.error()` for the partial-save terminal warning:** use `logger.warning()` — this is a warning about an incomplete save, not an error stop.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Banner formatting | Custom string builder | f-string with Unicode literals | One line, already the pattern in `build_readme_content()` |
| Three-state reporting | State machine | `partial_save: bool` field on `BatchResult` | Simpler than enum; existing `success` bool already provides the base |
| Terminal warning highlighting | Custom ANSI codes | `logger.warning()` | Already bold yellow via Rich theme; consistent with all other warnings in codebase |
| Arg flag parsing | Manual `sys.argv` inspection | `argparse` `add_argument("--partial-save", action="store_true")` | Already the pattern; pre-extraction only needed for URL/file positionals |

---

## Common Pitfalls

### Pitfall 1: Forgetting the Batch Path

**What goes wrong:** `process_batch_item()` in `batch.py` calls `verify_solution_with_progress()` directly (line 215) and currently ignores its return value when tests fail (line 218 just logs "Verification issues detected, continuing anyway..."). The batch path is a completely separate code path from `run_workflow()` — changes to `run_workflow()` do not affect it.

**Why it happens:** The batch path was written to "always continue" before partial save was a concept. It has its own control flow.

**How to avoid:** Update `process_batch_item()` in the same commit as `run_workflow()`. Apply the same syntax-vs-test-failure branching logic independently in both functions.

**Warning signs:** Tests for batch partial save failing while single-run tests pass.

### Pitfall 2: `verify_solution_with_progress()` Return Type Change Breaks Both Call Sites

**What goes wrong:** Changing the return type from `bool` to `VerificationResult` breaks two callers:
1. `run_workflow()` in `workflows.py` line 421: `if not verify_solution_with_progress(...)`
2. `process_batch_item()` in `batch.py` line 215: `if not verify_solution_with_progress(...)`

Both use the old return as a truthy bool gate. After the change, both must be updated to use `verification.syntax_valid` and `verification.all_passed` explicitly.

**How to avoid:** Search for all call sites of `verify_solution_with_progress` before committing the signature change. There are exactly two.

### Pitfall 3: Banner Appears on Full-Success Saves

**What goes wrong:** If `tests_passed` and `tests_run` are always passed to `build_readme_content()`, the banner appears on every save, including full-success ones.

**How to avoid:** Only pass counts when a partial save is occurring. Use `Optional[int] = None` with an explicit `if tests_passed is not None` guard. For full-success and dry-run paths, pass `None` (or omit the argument entirely).

### Pitfall 4: Banner Position Broken When `documentation.startswith("#")`

**What goes wrong:** `build_readme_content()` has a short-circuit at line 283: `if documentation.startswith("#"): return documentation`. This completely skips the header and would also skip any banner prepended before the header block.

**How to avoid:** The banner must be prepended after all header/documentation assembly, as the very first thing. Restructure the function so the banner is prepended to the final assembled string at the end, not before the early-return branch.

Specifically:
```python
result = documentation if documentation.startswith("#") else header + documentation
return banner + result  # banner is "" for full-success, populated for partial
```

### Pitfall 5: `--partial-save` Not Threaded to `run_batch()`

**What goes wrong:** `run_batch()` calls `process_batch_item()` with a fixed set of kwargs (lines 311-321 in `batch.py`). If `--partial-save` is added to the batch subparser but not threaded through `run_batch()` to `process_batch_item()`, it is silently ignored in batch mode.

**How to avoid:** Add `partial_save=getattr(args, "partial_save", False)` to the `process_batch_item()` call in `run_batch()`.

### Pitfall 6: Exit Code in Non-Interactive Partial Save

**What goes wrong:** In non-interactive mode (`args.url is not None`), `main()` calls `sys.exit(1)` on failure. If `partial_save=True` and tests fail, `run_workflow()` returns `True` (docs were saved). `main()` should exit 0, which is the correct behavior. No special handling needed — as long as `run_workflow()` returns `True` on partial save success, the existing `sys.exit(1)` gate only fires when `run_workflow()` returns `False`.

**How to avoid:** Verify that `run_workflow()` returns `True` (not `False`) after a successful partial save. The current exit-code logic in `main()` handles it correctly without changes.

### Pitfall 7: Batch `continue_on_error` Interaction

**What goes wrong:** In `run_batch()` line 325: `if not result.success and not args.continue_on_error: break`. A partial save sets `result.success = True`, so this gate is correctly bypassed — batch processing continues. This is the desired behavior. No change needed here.

**Warning signs:** If `partial_save` is mistakenly stored as `success=False`, batch will stop unexpectedly.

---

## Code Examples

### Current `build_readme_content()` (generator.py lines 261-286)

```python
# Source: src/algo_atlas/core/generator.py
def build_readme_content(
    problem: ProblemData,
    documentation: str,
) -> str:
    header = f"# {problem.number}. {problem.title}\n\n"
    header += f"**Difficulty:** {problem.difficulty}\n\n"
    header += f"**Topics:** {', '.join(problem.topic_tags)}\n\n"
    header += "**LeetCode Link:** [Problem]"
    header += f"(https://leetcode.com/problems/{problem.slug}/)\n\n"
    header += "---\n\n"

    if documentation.startswith("#"):
        return documentation  # PITFALL: skips header AND would skip banner

    return header + documentation
```

### Current `verify_solution_with_progress()` return (workflows.py line 132)

```python
# Source: src/algo_atlas/cli/workflows.py
return result.syntax_valid  # True even when tests fail — this is the problem to fix
```

### Current verification gate in `run_workflow()` (workflows.py lines 421-429)

```python
# Source: src/algo_atlas/cli/workflows.py
if not verify_solution_with_progress(
    logger, solution_code, problem, language=language
):
    if non_interactive:
        return False
    if not logger.confirm(
        "Continue despite verification issues?", default=False
    ):
        return False
```

### `logger.warning()` signature (logger.py line 108)

```python
# Source: src/algo_atlas/utils/logger.py
def warning(self, message: str) -> None:
    """Print warning message with yellow indicator."""
    self.console.print(f" [warning]![/warning] [warning]{message}[/warning]")
```

### `BatchResult` current shape (batch.py lines 29-36)

```python
# Source: src/algo_atlas/cli/batch.py
@dataclass
class BatchResult:
    url: str
    success: bool
    problem_title: Optional[str] = None
    error: Optional[str] = None
    # New field to add: partial_save: bool = False
```

---

## Runtime State Inventory

Step 2.5: SKIPPED — This is not a rename/refactor/migration phase.

---

## Environment Availability

Step 2.6: SKIPPED — This phase has no external dependencies beyond those already required by the project. All changes are pure Python code modifications to existing modules.

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 7.4.0+ with pytest-cov |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]` |
| Quick run command | `pytest tests/test_cli.py tests/test_workflows.py -x -v` |
| Full suite command | `pytest` |

The existing `tests/test_cli.py` covers `parse_args`, `BatchItem`, `BatchResult`, and batch file parsing. No `tests/test_workflows.py` currently exists — it is a Wave 0 gap.

### Phase Requirements to Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| SAVE-01 | `--partial-save` flag parsed correctly; `args.partial_save` is True/False | unit | `pytest tests/test_cli.py::TestParseArgs -x -v` | Partial — new test cases needed in existing file |
| SAVE-01 | Without `--partial-save`, test failure causes hard-abort in `run_workflow()` | unit | `pytest tests/test_workflows.py::TestRunWorkflow -x -v` | No — Wave 0 gap |
| SAVE-02 | With `--partial-save`, test failure continues and `logger.warning` is called | unit | `pytest tests/test_workflows.py::TestRunWorkflow -x -v` | No — Wave 0 gap |
| SAVE-03 | `build_readme_content()` prepends banner when counts are passed | unit | `pytest tests/test_generator.py::TestBuildReadmeContent -x -v` | No — Wave 0 gap |
| SAVE-03 | `build_readme_content()` does NOT prepend banner on full success | unit | `pytest tests/test_generator.py::TestBuildReadmeContent -x -v` | No — Wave 0 gap |
| SAVE-04 | Syntax error causes hard-abort even with `--partial-save=True` | unit | `pytest tests/test_workflows.py::TestRunWorkflow -x -v` | No — Wave 0 gap |
| SAVE-05 | Batch summary shows three buckets: full success, partial save, full failure | unit | `pytest tests/test_batch.py::TestDisplayBatchSummary -x -v` | No — Wave 0 gap |
| SAVE-05 | `BatchResult.partial_save` field exists with correct default | unit | `pytest tests/test_cli.py::TestBatchResult -x -v` | Partial — new test cases needed |

### Sampling Rate

- **Per task commit:** `pytest tests/test_cli.py tests/test_workflows.py tests/test_generator.py tests/test_batch.py -x`
- **Per wave merge:** `pytest` (full suite)
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps

- [ ] `tests/test_workflows.py` — covers SAVE-01 (hard-abort without flag), SAVE-02 (continue with flag + warning), SAVE-04 (syntax hard-abort regardless of flag)
- [ ] `tests/test_generator.py` — covers SAVE-03 (banner present/absent based on Optional counts, banner is first line, banner position with `documentation.startswith("#")` branch)
- [ ] `tests/test_batch.py` — covers SAVE-05 (three-bucket display, `BatchResult.partial_save` field, `process_batch_item()` returns partial result on test failure with flag)

New test cases in existing files:
- [ ] `tests/test_cli.py::TestParseArgs` — add `test_partial_save_flag`, `test_partial_save_default_false`, `test_batch_partial_save_flag`
- [ ] `tests/test_cli.py::TestBatchResult` — add `test_partial_save_field_default`, `test_partial_save_field_set`

---

## Key Facts Confirmed by Code Inspection

All findings below are HIGH confidence — confirmed directly from source files.

1. **`verify_solution_with_progress()` returns `result.syntax_valid`** (workflows.py line 132) — this is why test failures currently do not abort. Changing this return to the full `VerificationResult` is the root fix.

2. **`VerificationResult` has all needed fields** (`syntax_valid`, `syntax_error`, `tests_run`, `tests_passed`, `all_passed` property) — verifier.py lines 27-47. No changes to `verifier.py` needed.

3. **`build_readme_content()` short-circuits when `documentation.startswith("#")`** (generator.py line 283) — the banner must be prepended to the final assembled string, not before this branch.

4. **`batch.py` calls `verify_solution_with_progress()` independently** (batch.py line 215) — both call sites must be updated.

5. **`--dry-run` is on both root and batch parsers** (args.py lines 57, 116) — use the same pattern for `--partial-save`.

6. **`logger.warning()` is bold yellow via Rich theme** (logger.py line 108, theme line 29) — already a prominent visual style; no custom Rich formatting needed beyond calling `logger.warning()` with a clear message.

7. **`BatchResult` uses `@dataclass`** (batch.py line 29) — adding `partial_save: bool = False` is a backward-compatible field addition. All existing `BatchResult(url=..., success=..., ...)` call sites continue to work.

8. **`display_batch_summary()` currently uses two buckets** — `successful` and `failed` (batch.py lines 367-368). The partial bucket is the new third.

9. **`run_batch()` passes `skip_verification`, `dry_run`, `language` to `process_batch_item()`** (batch.py lines 311-321) — `partial_save` must be added to this call using `getattr(args, "partial_save", False)`.

10. **`process_batch_item()` currently logs "Verification issues detected, continuing anyway..."** (batch.py line 218) when tests fail — this unconditional continue becomes conditional on `partial_save`.

---

## State of the Art

| Old Pattern | Current (Phase 2) Pattern | When Changed | Impact |
|-------------|--------------------------|--------------|--------|
| `verify_solution_with_progress()` returns `bool` | Returns `VerificationResult` | Phase 2 | Callers get full test detail |
| Test failure silently continues to save | Test failure hard-aborts by default | Phase 2 | Breaking behavior change — intentional, per CONTEXT.md |
| `BatchResult` has 2 outcome states (success/failure) | 3 states: success, partial save, failure | Phase 2 | Summary display adds third bucket |
| `build_readme_content()` takes `(problem, documentation)` | Adds optional `(tests_passed, tests_run)` | Phase 2 | Backward-compatible via Optional defaults |

---

## Open Questions

1. **`generate_docs_with_progress()` threading approach**
   - What we know: There are two options (thread counts through the function vs. call `build_readme_content()` directly in `run_workflow()`). CONTEXT.md says planner decides.
   - What's unclear: Option A (thread through `generate_docs_with_progress()`) changes a function also called from `process_batch_item()` in batch.py — counts would need to flow through that call too. Option B (call `build_readme_content()` separately) avoids this but splits README assembly across two functions.
   - Recommendation: Option A is cleaner for batch mode consistency. The planner should pick one and document it in the plan; both are viable.

2. **Interactive mode (main loop) and `--partial-save`**
   - What we know: The main loop (workflows.py lines 670-683) calls `run_workflow()` with no `partial_save` arg currently.
   - What's unclear: Whether the `--partial-save` flag should also be available in interactive mode (no URL positionals).
   - Recommendation: Yes — `--partial-save` is a root-level flag and should apply to both interactive and non-interactive single-run paths. Pass `getattr(args, "partial_save", False)` to `run_workflow()` in both the non-interactive block and the main loop.

---

## Sources

### Primary (HIGH confidence)
- Direct code inspection: `src/algo_atlas/cli/workflows.py` — full file read; all control flow, return types, and call sites confirmed
- Direct code inspection: `src/algo_atlas/cli/batch.py` — full file read; `BatchResult`, `process_batch_item()`, `display_batch_summary()`, `run_batch()` confirmed
- Direct code inspection: `src/algo_atlas/core/verifier.py` — `VerificationResult` fields confirmed
- Direct code inspection: `src/algo_atlas/core/generator.py` — `build_readme_content()` short-circuit confirmed
- Direct code inspection: `src/algo_atlas/cli/args.py` — `--dry-run` placement precedent confirmed
- Direct code inspection: `src/algo_atlas/utils/logger.py` — `logger.warning()` style confirmed
- Direct code inspection: `pyproject.toml` — pytest configuration confirmed
- Direct code inspection: `.planning/phases/02-partial-save/02-CONTEXT.md` — all locked decisions

### Secondary (MEDIUM confidence)
- Direct code inspection: `tests/test_cli.py` — existing test pattern confirmed; `TestParseArgs` and `TestBatchResult` classes identified as extension points

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new libraries; all confirmed present
- Architecture patterns: HIGH — all patterns derived from direct source file inspection, not inference
- Pitfalls: HIGH — all pitfalls verified by reading the actual code paths
- Test gaps: HIGH — confirmed by listing `tests/` directory

**Research date:** 2026-03-30
**Valid until:** Until any of the four source files change (workflows.py, batch.py, generator.py, args.py)

## Project Constraints (from CLAUDE.md)

CLAUDE.md does not exist in this project. No project-level overrides to document. Apply MEMORY.md conventions:
- All formatting runs (`black`, `isort`) are a separate commit after functional commits
- Never add unused imports — flake8 CI enforcement
- Only import what is used in that commit
- 1-line commit messages
- Work on feature branch, never main
