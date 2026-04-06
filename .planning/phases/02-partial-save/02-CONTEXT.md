# Phase 2: Partial Save - Context

**Gathered:** 2026-03-30
**Status:** Ready for planning

<domain>
## Phase Boundary

Add a `--partial-save` flag so that when test cases fail, docs are saved to vault
with a prominent warning instead of hard-aborting. Syntax errors always hard-abort
regardless of `--partial-save`. Without the flag, test failures must hard-abort
(this requires flipping the current behavior where test failures silently continue —
`verify_solution_with_progress()` currently returns `result.syntax_valid`, which is
True even when tests fail, so the workflow currently saves regardless; Phase 2
introduces the hard-abort as the new default and `--partial-save` as the opt-in to
save with a warning).

</domain>

<decisions>
## Implementation Decisions

### Documentation Note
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

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Requirements
- `.planning/REQUIREMENTS.md` §SAVE — Partial Save on Test Failure (SAVE-01 through
  SAVE-05) — the five acceptance criteria for this phase

### Architecture
- `.planning/codebase/ARCHITECTURE.md` — module structure; note that `workflows.py`
  is the hot zone touched by all four phases

### Key Source Files
- `src/algo_atlas/cli/workflows.py` — `run_workflow()`, `verify_solution_with_progress()`,
  `build_readme_content()` (or wherever it lives)
- `src/algo_atlas/cli/batch.py` — `BatchResult`, `process_single_item()`,
  `display_batch_summary()`
- `src/algo_atlas/core/verifier.py` — `VerificationResult` dataclass fields

No external specs — requirements fully captured in decisions above and REQUIREMENTS.md.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `verify_solution_with_progress()` in `workflows.py`: Currently returns
  `result.syntax_valid` (True when tests fail but syntax valid). Needs to either
  return a richer value or be wrapped so `run_workflow()` can distinguish syntax
  errors from test failures.
- `VerificationResult` dataclass: Has `syntax_valid`, `tests_passed`, `tests_run`,
  `all_passed` (property) — all the fields needed for the banner text and hard-abort
  logic are already present.
- `build_readme_content()`: The natural injection point for the top banner; receives
  problem data and generated content — needs `tests_passed`/`tests_run` added.
- `BatchResult` dataclass: Has `success: bool` and `error: Optional[str]`. A
  `partial_save: bool = False` field would cleanly represent the third state without
  breaking existing callers.
- `display_batch_summary()`: Currently buckets into `successful`/`failed`/`skipped`.
  Needs a third bucket for partial-save items.

### Established Patterns
- `logger.warning()` is used throughout for non-fatal issues — use for the terminal
  warning; escalate with multiple lines if the logger supports it.
- `sys.exit(1)` in `main()` for hard failures — the test-failure hard-abort should
  follow the same pattern established in Phase 1 (D-02 from Phase 1 CONTEXT.md).
- `--dry-run` is a root-level flag (not subcommand-scoped) — `--partial-save` should
  follow the same placement for consistency.

### Integration Points
- `run_workflow()` is the single integration point for the single-run path — all
  partial-save logic for interactive and non-interactive modes flows through here.
- `process_single_item()` in `batch.py` calls `verify_solution_with_progress()` and
  `save_to_vault()` directly — partial-save for batch is wired here, not in
  `run_workflow()`.
- `workflows.py` is a hot zone shared with Phases 3 and 4 — keep changes minimal
  and self-contained to reduce future merge complexity.

</code_context>

<specifics>
## Specific Ideas

- Banner format exactly as discussed:
  `> ⚠️ **Partial Save** — N/M test cases passed. Solution may be incomplete.`
  This is a Markdown blockquote so it renders visually distinct in GitHub and
  Obsidian, consistent with the vault's existing README style.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 02-partial-save*
*Context gathered: 2026-03-30*
