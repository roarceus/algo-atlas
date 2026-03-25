---
phase: 1
slug: non-interactive-mode
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-23
---

# Phase 1 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.4.0+ |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]` |
| **Quick run command** | `pytest tests/test_cli.py -x -q` |
| **Full suite command** | `pytest tests/ -v --cov=algo_atlas --cov-report=term-missing` |
| **Estimated runtime** | ~30 seconds |

---

## Sampling Rate

- **After every task commit:** Run `pytest tests/test_cli.py -x -q`
- **After every plan wave:** Run `pytest tests/ -v --cov=algo_atlas --cov-report=term-missing`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** ~30 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 1-01-01 | 01 | 1 | CLI-01, CLI-02, CLI-04, CLI-05 | unit | `pytest tests/test_cli.py::TestParseArgs -x` | ❌ W0 | ⬜ pending |
| 1-01-02 | 01 | 1 | CLI-01, CLI-03, D-02 | unit (mock) | `pytest tests/test_cli.py::TestMainNonInteractive -x` | ❌ W0 | ⬜ pending |
| 1-01-03 | 01 | 1 | CLI-04 | unit (mock) | `pytest tests/test_cli.py::TestMainInteractive -x` | ❌ W0 | ⬜ pending |
| 1-01-04 | 01 | 1 | CLI-01, CLI-02, D-01 | unit (mock) | `pytest tests/test_cli.py::TestRunWorkflowNonInteractive -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_cli.py` — add to `TestParseArgs`: `test_url_positional`, `test_url_and_file_positionals`, `test_status_command`, `test_url_does_not_consume_batch`
- [ ] `tests/test_cli.py` — create `TestRunWorkflowNonInteractive` class covering prompt suppression and file pre-supply
- [ ] `tests/test_cli.py` — create `TestMainNonInteractive` class covering single-shot execution and `sys.exit(1)` on failure
- [ ] `tests/test_cli.py` — create `TestMainInteractive` class verifying loop still fires when no positionals given

No new framework or fixture infrastructure needed — `tests/test_cli.py` already has
`unittest.mock.patch` and `pytest` infrastructure in place.

---

## Manual-Only Verifications

*All phase behaviors have automated verification.*

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 30s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
