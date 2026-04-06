---
phase: 2
slug: partial-save
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-30
---

# Phase 2 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.x |
| **Config file** | `pyproject.toml` |
| **Quick run command** | `pytest tests/ -x -q` |
| **Full suite command** | `pytest tests/ -v` |
| **Estimated runtime** | ~30 seconds |

---

## Sampling Rate

- **After every task commit:** Run `pytest tests/ -x -q`
- **After every plan wave:** Run `pytest tests/ -v`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 30 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 2-01-01 | 01 | 1 | SAVE-01 | unit | `pytest tests/test_partial_save.py -x -q` | ❌ W0 | ⬜ pending |
| 2-01-02 | 01 | 1 | SAVE-02 | unit | `pytest tests/test_partial_save.py -x -q` | ❌ W0 | ⬜ pending |
| 2-01-03 | 01 | 1 | SAVE-03 | unit | `pytest tests/test_partial_save.py -x -q` | ❌ W0 | ⬜ pending |
| 2-02-01 | 02 | 2 | SAVE-04 | unit | `pytest tests/test_partial_save.py -x -q` | ❌ W0 | ⬜ pending |
| 2-02-02 | 02 | 2 | SAVE-05 | unit | `pytest tests/test_batch.py -x -q` | ✅ | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_partial_save.py` — stubs for SAVE-01, SAVE-02, SAVE-03, SAVE-04 (partial-save flag behavior, hard-abort preservation, syntax-error gate, doc banner)
- [ ] `tests/conftest.py` — verify no new fixtures needed for `--partial-save` flag

*tests/test_batch.py already exists and covers SAVE-05 batch mode behavior.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Interactive main loop respects `--partial-save` | SAVE-01 | Requires full interactive session | Run `algo-atlas --partial-save` interactively with a failing solution; confirm it saves and warns |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 30s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
