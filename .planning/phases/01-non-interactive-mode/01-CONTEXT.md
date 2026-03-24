# Phase 1: Non-Interactive Mode - Context

**Gathered:** 2026-03-23
**Status:** Ready for planning

<domain>
## Phase Boundary

Add `url` and `file` as optional positional args to the root argparse parser so that
`algo-atlas <url> <file>` runs the full add workflow — scrape, verify, generate, save —
with zero interactive prompts. Existing interactive mode (`algo-atlas` with no args) must
remain unchanged. No new capabilities are introduced; this phase is purely about argument
plumbing and prompt suppression.

</domain>

<decisions>
## Implementation Decisions

### Failure Behavior
- **D-01:** In non-interactive mode (both positional args supplied), all `confirm()` prompts
  are suppressed. Any failure auto-exits with an error message — no confirmation requested.
  Specifically: syntax error → print error + exit; documentation generation failure →
  print error + exit. There is no auto-continue fallback.

### Exit Codes
- **D-02:** When `run_workflow()` returns `False` in non-interactive mode, `main()` must
  call `sys.exit(1)`. This makes the tool composable in shell scripts and CI pipelines
  (`algo-atlas <url> <file> && do_next_thing`). Interactive mode exit code behavior is
  unchanged.

### URL-only Invocation (CLI-02)
- **D-03:** When only the URL is supplied (`algo-atlas <url>`), the solution input prompt
  is identical to the current interactive prompt — "Paste a file path or paste code
  directly, then enter END". No simplification. This is the existing `get_solution_code()`
  behavior and requires no change.

### Scope Boundary (Already Decided)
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

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Requirements
- `.planning/REQUIREMENTS.md` §CLI — Non-Interactive Mode (CLI-01 through CLI-05) — the
  five acceptance criteria for this phase

### Architecture
- `.planning/codebase/ARCHITECTURE.md` — overall module structure and entry point flow

No external specs — requirements fully captured in decisions above and REQUIREMENTS.md.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `src/algo_atlas/cli/args.py` `parse_args()`: Root parser + subparsers. Needs `url` and
  `file` added as `nargs='?'` positionals to the root parser.
- `src/algo_atlas/cli/input_handlers.py` `get_solution_code()`: Already handles file paths
  by checking known extensions and `Path(text).exists()`. The positional `<file>` arg
  will pre-supply what this function currently prompts for.
- `src/algo_atlas/cli/input_handlers.py` `get_leetcode_url()`: Currently prompts; will be
  bypassed when `url` positional is supplied.
- `src/algo_atlas/cli/workflows.py` `run_workflow()`: Contains two `logger.confirm()` calls
  that must be suppressed in non-interactive mode — needs a way to detect non-interactive
  invocation (e.g., a parameter or pre-validated args passed in).
- `src/algo_atlas/cli/workflows.py` `main()`: Contains the "Process another problem?" loop
  that must be skipped when both positional args are present.

### Established Patterns
- `argparse` with `nargs='?'` for optional positionals is the existing pattern used on the
  `search` subcommand (`query` arg). Same approach applies here.
- `sys.exit(1)` is used in `main()` for startup check failures — the same pattern applies
  to non-interactive workflow failures.

### Integration Points
- `main()` in `workflows.py` is the single entry point — all changes flow through here.
- `run_workflow()` is called once per loop iteration — needs to receive pre-supplied url/
  file args to bypass the interactive prompts inside it.

</code_context>

<specifics>
## Specific Ideas

No specific requirements — open to standard approaches.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 01-non-interactive-mode*
*Context gathered: 2026-03-23*
