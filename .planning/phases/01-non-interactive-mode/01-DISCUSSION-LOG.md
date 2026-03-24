# Phase 1: Non-Interactive Mode - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-03-23
**Phase:** 01-non-interactive-mode
**Areas discussed:** Failure behavior, Exit codes, URL-only invocation

---

## Failure Behavior

| Option | Description | Selected |
|--------|-------------|----------|
| Auto-exit on any failure | Syntax error → print error + exit. Docs generation fails → print error + exit. No confirm prompts — clean failure for scripting. | ✓ |
| Auto-continue through non-fatal failures | Syntax error blocks (always hard), but docs failure → save anyway without prompting. Maximize chance of producing a vault entry. | |
| You decide | Let the planner pick the right behavior | |

**User's choice:** Auto-exit on any failure
**Notes:** All confirm() prompts suppressed in non-interactive mode. Any failure is a hard exit.

---

## Exit Codes

| Option | Description | Selected |
|--------|-------------|----------|
| Yes — non-zero on failure | sys.exit(1) when run_workflow returns False in non-interactive mode. Makes the tool composable in shell scripts and CI pipelines. | ✓ |
| No — keep current behavior | main() already exits cleanly (code 0) even on failure. No change to exit code behavior. | |
| Yes — and also for interactive mode | Make exit code consistent across all invocation modes, not just non-interactive. | |

**User's choice:** Yes — non-zero on failure (non-interactive mode only)
**Notes:** Interactive mode exit code unchanged. sys.exit(1) added only when running with positional args and workflow fails.

---

## URL-only Invocation

| Option | Description | Selected |
|--------|-------------|----------|
| Same as interactive | Show the current multi-line prompt: "Paste a file path or paste code directly, then enter END". URL was pre-supplied, file step is unchanged. | ✓ |
| Simplified — accept file path only | In URL-only mode, just say "Enter path to solution file:" since the full paste flow feels odd when you're already scripting. | |
| You decide | Let the planner keep existing behavior as-is | |

**User's choice:** Same as interactive
**Notes:** get_solution_code() behavior unchanged when only URL is pre-supplied. No simplification needed.

---

## Claude's Discretion

- Argparse structural approach for adding positionals alongside subparsers
- How to thread non-interactive signal through run_workflow() (parameter vs. restructured function)

## Deferred Ideas

None.
