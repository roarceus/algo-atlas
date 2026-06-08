---
phase: 03
slug: problem-caching
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-06-08
---

# Phase 03 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.4.0+ |
| **Config file** | `pyproject.toml` [tool.pytest.ini_options] |
| **Quick run command** | `pytest tests/test_caching.py -x -q` |
| **Full suite command** | `pytest tests/ -v --cov=algo_atlas --cov-report=term-missing` |
| **Estimated runtime** | ~5 seconds (quick), ~45 seconds (full) |

---

## Sampling Rate

- **After every task commit:** Run `pytest tests/test_caching.py -x -q`
- **After every plan wave:** Run `pytest tests/ -v --cov=algo_atlas --cov-report=term-missing`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** ~5 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 03-01-01 | 01 | 1 | CACHE-01, CACHE-05 | unit | `pytest tests/test_caching.py::TestCacheWrite tests/test_caching.py::TestCacheFormat -x` | ❌ W0 | ⬜ pending |
| 03-01-02 | 01 | 1 | CACHE-02 | unit | `pytest tests/test_caching.py::TestCacheHit -x` | ❌ W0 | ⬜ pending |
| 03-01-03 | 01 | 1 | CACHE-03 | unit | `pytest tests/test_caching.py::TestNoCache -x` | ❌ W0 | ⬜ pending |
| 03-01-04 | 01 | 1 | CACHE-04 | unit | `pytest tests/test_caching.py::TestTTL -x` | ❌ W0 | ⬜ pending |
| 03-02-01 | 02 | 2 | CACHE-06 | unit | `pytest tests/test_caching.py::TestStatusCacheSection -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_caching.py` — new file with 6 test classes covering CACHE-01 through CACHE-06
- [ ] `tests/conftest.py` update — add `cache_dir` fixture using `tmp_path` to avoid writing to real `~/.cache` during tests; add `no_cache_settings` fixture patching `get_settings()` with custom TTL

*Existing infrastructure (pytest, pyproject.toml) covers the framework — no new installs needed.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Cache miss on first-ever run (no cache file) | CACHE-02 | Integration — requires real network | Run `algo-atlas <url> <file>` on a fresh problem; verify JSON appears in `~/.cache/algo-atlas/problems/` |
| No network request on cache hit | CACHE-02 | Integration — requires traffic inspection | Run same URL twice; confirm no outbound GraphQL request on second run (e.g., via Wireshark or proxy) |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 5s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
