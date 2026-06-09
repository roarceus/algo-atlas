# Requirements — AlgoAtlas v2 Milestone

**Project:** AlgoAtlas CLI Improvements
**Milestone:** Workflow friction removal — 4 features for daily use
**Generated:** 2026-03-19

---

## v1 Requirements

### CLI — Non-Interactive Mode

- [x] **CLI-01**: User can pass URL and solution file as positional args (`algo-atlas <url> <file>`) to run end-to-end without any interactive prompts
- [x] **CLI-02**: User can pass only URL as positional arg (`algo-atlas <url>`) to skip the URL prompt while still being prompted for solution code
- [x] **CLI-03**: When positional args are provided, the tool exits after processing one problem (no "process another?" loop)
- [x] **CLI-04**: Existing interactive mode (`algo-atlas` with no args) continues to work unchanged with no behavior regression
- [x] **CLI-05**: All existing subcommands (`batch`, `search`, `status`) continue to work correctly alongside root-level positional args

### CACHE — Problem Caching

- [x] **CACHE-01**: After scraping a problem for the first time, problem data is cached to `~/.cache/algo-atlas/problems/{slug}.json`
- [x] **CACHE-02**: Re-running the same problem URL reads from cache instead of making a network request to LeetCode
- [x] **CACHE-03**: User can bypass cache for a single run with `--no-cache` flag, forcing a fresh scrape without deleting the cache
- [x] **CACHE-04**: Cached problem data expires after a configurable TTL (default: 7 days); expired cache triggers a fresh scrape and re-caches
- [x] **CACHE-05**: Cache entries include a `fetched_at` timestamp and `cache_version` field for forward compatibility
- [x] **CACHE-06**: `algo-atlas status` shows cache directory path and count of currently cached problems

### SAVE — Partial Save on Test Failure

- [x] **SAVE-01**: User can opt into partial save with `--partial-save` flag; without this flag, test failures continue to hard-fail as before
- [x] **SAVE-02**: When `--partial-save` is active and tests fail, docs are saved and a prominent warning is shown in terminal output
- [x] **SAVE-03**: Generated documentation includes an explicit note showing "N/M test cases passed" when saved under partial-save conditions
- [x] **SAVE-04**: Syntax errors always cause hard failure regardless of `--partial-save` (only test failures trigger partial save)
- [x] **SAVE-05**: Batch processing summary report distinguishes between full success, partial save (tests failed), and full failure

### UPDATE — Update Mode

- [ ] **UPDATE-01**: User can regenerate and overwrite docs for an existing vault entry using `--update` flag
- [ ] **UPDATE-02**: `--update` fails immediately with a clear error if the specified problem is not found in the vault
- [ ] **UPDATE-03**: `--update` overwrites the existing solution file and generated README in-place in the vault
- [ ] **UPDATE-04**: `--update` uses `update/{number}-{slug}` branch prefix (distinct from `add/{number}-{slug}`) to prevent branch name collisions
- [ ] **UPDATE-05**: `--update` does not open a PR by default; user must explicitly pass `--pr` to create one

---

## v2 Requirements (deferred)

- Interactive cache management: `--clear-cache`, `--list-cache` subcommands — visible in `status` is sufficient for v1
- `--update` in batch mode — interaction with batch error-continue logic adds complexity
- Auto-detect language from file extension in non-interactive mode — creates invisible/surprising behavior
- Cache stored in vault repo — cache is machine-local ephemeral state
- `--update --docs-only` sub-flag — overwrite docs but keep existing solution file unchanged

---

## Out of Scope

- Web UI or browser extension — not aligned with CLI-first philosophy
- `--update` with diff/merge UI — this is a doc tool, not a VCS UI
- Per-language cache splitting — `code_snippets_raw` already stores all language variants; slug key is sufficient
- Interactive cache management commands in v1 — deferred to v2

---

## Traceability

| REQ-ID | Phase | Status |
|--------|-------|--------|
| CLI-01 | Phase 1 | Complete |
| CLI-02 | Phase 1 | Complete |
| CLI-03 | Phase 1 | Complete |
| CLI-04 | Phase 1 | Complete |
| CLI-05 | Phase 1 | Complete |
| CACHE-01 | Phase 3 | Complete |
| CACHE-02 | Phase 3 | Complete |
| CACHE-03 | Phase 3 | Complete |
| CACHE-04 | Phase 3 | Complete |
| CACHE-05 | Phase 3 | Complete |
| CACHE-06 | Phase 3 | Complete |
| SAVE-01 | Phase 2 | Complete |
| SAVE-02 | Phase 2 | Complete |
| SAVE-03 | Phase 2 | Complete |
| SAVE-04 | Phase 2 | Complete |
| SAVE-05 | Phase 2 | Complete |
| UPDATE-01 | Phase 4 | Pending |
| UPDATE-02 | Phase 4 | Pending |
| UPDATE-03 | Phase 4 | Pending |
| UPDATE-04 | Phase 4 | Pending |
| UPDATE-05 | Phase 4 | Pending |

---

## Open Questions (resolved during requirements)

| Question | Decision |
|----------|----------|
| `--partial-save` opt-in vs `--strict` opt-out? | Opt-in (`--partial-save`) — existing behavior unchanged |
| Cache path: `~/.cache/` vs `%LOCALAPPDATA%`? | `~/.cache/algo-atlas/` — consistent with existing `~/.config/` convention |
| `--update` auto-PR? | No auto-PR by default — must pass `--pr` explicitly |
| `cache_ttl_days` in config/settings.py? | Configurable via settings; add optional `cache_ttl_days` to `LeetCodeSettings` |
