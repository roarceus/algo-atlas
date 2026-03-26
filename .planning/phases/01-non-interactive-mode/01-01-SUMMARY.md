---
phase: 01-non-interactive-mode
plan: 01
subsystem: cli
tags: [argparse, cli, parse_args, positional-args, pytest]

requires: []
provides:
  - "parse_args() returns args.url and args.file optional positionals for non-interactive mode"
  - "7 new TestParseArgs tests covering URL-only, URL+file, subcommand coexistence"
affects:
  - 01-02 (threads url/file into run_workflow())

tech-stack:
  added: []
  patterns:
    - "Pre-process sys.argv to extract http-prefixed URL token before argparse subparser dispatch (Python 3.14 compatibility)"

key-files:
  created: []
  modified:
    - src/algo_atlas/cli/args.py
    - tests/test_cli.py

key-decisions:
  - "Pre-process sys.argv to extract URL before argparse sees it — required because Python 3.14 argparse rejects non-subcommand tokens as invalid choices even with nargs='?' positionals on root parser"
  - "Attach url/file to namespace post-parse rather than using argparse nargs='?' positionals — avoids Python 3.14 subparser/positional conflict entirely"
  - "Skip overwriting args.file when args.command == 'batch' — preserves batch subparser's file value"

patterns-established:
  - "Pattern: pre-extract argv tokens matching http before parser.parse_args() to support URL as root positional alongside subparsers"

requirements-completed: [CLI-01, CLI-02, CLI-04, CLI-05]

duration: 35min
completed: 2026-03-26
---

# Phase 1 Plan 01: Add positional url/file args to parse_args() Summary

**parse_args() extended with optional url and file positionals via argv pre-processing, enabling non-interactive CLI invocation without breaking subcommands on Python 3.14**

## Performance

- **Duration:** ~35 min
- **Started:** 2026-03-26T02:35:00Z
- **Completed:** 2026-03-26T03:10:23Z
- **Tasks:** 1
- **Files modified:** 2

## Accomplishments

- Added optional `url` and `file` attributes to `parse_args()` return value
- `algo-atlas <url>`, `algo-atlas <url> <file>`, and `algo-atlas` (no args) all parse correctly
- `batch`, `search`, and `status` subcommands continue to work with no regression
- 7 new `TestParseArgs` tests cover CLI-01, CLI-02, CLI-04, CLI-05 requirements
- All 31 `test_cli.py` tests pass; black/isort formatting applied

## Task Commits

1. **Task 1: Add positional args to parse_args() and write parser tests** - `d6c1fed` (feat)

## Files Created/Modified

- `src/algo_atlas/cli/args.py` - Added argv pre-processing loop to extract URL/file before argparse dispatch; attaches to namespace post-parse
- `tests/test_cli.py` - 7 new test methods in TestParseArgs: test_url_positional, test_url_and_file_positionals, test_no_args_has_url_none, test_url_does_not_consume_batch, test_url_does_not_consume_search, test_status_command, test_url_with_dry_run

## Decisions Made

- Used argv pre-processing instead of `nargs="?"` positionals on root parser. The research recommended `nargs="?"` but Python 3.14's argparse rejects unrecognized tokens as invalid subcommand choices before optional positionals can consume them. Pre-processing is transparent to callers and maintains the same `args.url`/`args.file` interface.
- When `args.command == "batch"`, the batch subparser's `file` value is preserved and the root-level extracted `file` is discarded, avoiding namespace overwrite.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Python 3.14 argparse subparser/positional conflict**
- **Found during:** Task 1 (GREEN phase — making tests pass)
- **Issue:** The plan specified using `parser.add_argument("url", nargs="?")` and `parser.add_argument("file", nargs="?")` as root positionals after subparsers. In Python 3.14, argparse rejects non-subcommand bare tokens as invalid choices even when `nargs="?"` positionals are registered — `algo-atlas https://...` fails with "invalid choice: 'https://...'"
- **Fix:** Pre-process `sys.argv[1:]` before calling `parser.parse_args()`. Extract any token starting with `http` as the URL, and the next non-flag/non-subcommand token as the file. Strip them from argv, parse the remainder normally, then attach `url`/`file` to the namespace.
- **Files modified:** `src/algo_atlas/cli/args.py`
- **Verification:** All 13 TestParseArgs tests pass including all 7 new ones
- **Committed in:** `d6c1fed`

**2. [Rule 1 - Bug] Root file=None default overwrites batch subparser's file="batch.txt"**
- **Found during:** Task 1 (GREEN phase — making tests pass)
- **Issue:** Even with the argv pre-processing fix in place, if `args.file` were set from the extracted token when `args.command == "batch"`, the pre-extracted `file` would be `None` (batch file was not http-prefixed), but the batch subparser correctly sets `args.file = "batch.txt"`. No overwrite needed.
- **Fix:** Added `if args.command != "batch": args.file = file` when attaching namespace attributes.
- **Files modified:** `src/algo_atlas/cli/args.py`
- **Verification:** `test_batch_command` and `test_batch_with_flags` pass; `args.file == "batch.txt"` when batch subcommand is used
- **Committed in:** `d6c1fed`

---

**Total deviations:** 2 auto-fixed (both Rule 1 - Bug, related to Python 3.14 argparse behavior)
**Impact on plan:** Both fixes were necessary for correctness. The public interface (args.url, args.file) is identical to what the plan specified. No scope creep.

## Issues Encountered

- Python 3.14 argparse behavior differs from the research's expectation. The research noted `nargs='?'` gives subparsers priority, which was true for Python 3.9–3.12, but Python 3.14 strictly rejects any unrecognized token as a subcommand error before optional positionals can claim it.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- `parse_args()` now returns `args.url` and `args.file`; Plan 02 can read these in `main()` and thread them into `run_workflow()`
- No blockers — the argv pre-processing approach is forward-compatible with Plan 02's changes

---
*Phase: 01-non-interactive-mode*
*Completed: 2026-03-26*
