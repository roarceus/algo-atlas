# Phase 2: Partial Save - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-03-30
**Phase:** 02-partial-save
**Areas discussed:** Doc note placement

---

## Doc Note Placement

| Option | Description | Selected |
|--------|-------------|----------|
| Top banner | Warning block prepended before Claude-generated content — hard to miss, clearly signals partial-save conditions | ✓ |
| Metadata section | Added to the structured header/metadata table that build_readme_content() generates — clean, consistent with existing layout | |
| Injected into Claude prompt | Pass test result to the documentation generator so Claude mentions it naturally — integrated but less visible | |

**User's choice:** Top banner — prepended before all generated content as a Markdown blockquote:
`> ⚠️ **Partial Save** — N/M test cases passed. Solution may be incomplete.`

**Notes:** User selected the preview showing the banner as the very first line of the README, above the problem title.

---

## Claude's Discretion

- Warning appearance in terminal (single line vs block)
- How to pass VerificationResult to build_readme_content()
- BatchResult extension approach (enum vs additional bool)
- --partial-save flag placement (root parser vs subparser)
- Exit code in non-interactive + --partial-save mode

## Deferred Ideas

None.
