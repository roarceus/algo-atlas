# Roadmap: AlgoAtlas CLI Improvements

## Overview

This milestone removes four workflow friction points that block daily adoption of AlgoAtlas. The tool is already functional at v1.15.0; these four phases deliver non-interactive mode, partial save on test failure, local problem caching, and an update mode for re-generating existing vault entries. Every phase delivers one complete, independently verifiable capability, and each depends on the previous in build order.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Non-Interactive Mode** - Positional CLI args so the tool runs end-to-end without any prompts (completed 2026-03-26)
- [x] **Phase 2: Partial Save** - Save docs with a warning when tests fail instead of hard-aborting (completed 2026-04-04)
- [x] **Phase 3: Problem Caching** - Cache scraped problem data locally to skip the network on re-runs (completed 2026-06-09)
- [ ] **Phase 4: Update Mode** - Re-generate and overwrite vault docs for an already-documented problem

## Phase Details

### Phase 1: Non-Interactive Mode
**Goal**: Users can invoke the tool as a one-liner without interactive prompts
**Depends on**: Nothing (first phase)
**Requirements**: CLI-01, CLI-02, CLI-03, CLI-04, CLI-05
**Success Criteria** (what must be TRUE):
  1. Running `algo-atlas <url> <file>` completes the full add workflow — scrape, verify, generate, save — with zero interactive prompts
  2. Running `algo-atlas <url>` skips the URL prompt but still asks for the solution file
  3. Running `algo-atlas` with no args opens the interactive loop exactly as before (no regression)
  4. Running `algo-atlas batch`, `algo-atlas search`, and `algo-atlas status` all continue to work correctly when positional args exist on the root parser
  5. When both positional args are supplied, the tool exits after processing one problem and does not ask "process another?"
**Plans**: 2 plans

Plans:
- [x] 01-01-PLAN.md — Add url/file positional args to parser with tests
- [ ] 01-02-PLAN.md — Thread args through workflow/main for non-interactive mode

### Phase 2: Partial Save
**Goal**: Users can opt into saving docs even when test cases fail, with a clear warning
**Depends on**: Phase 1
**Requirements**: SAVE-01, SAVE-02, SAVE-03, SAVE-04, SAVE-05
**Success Criteria** (what must be TRUE):
  1. Running with `--partial-save` and a solution that fails tests saves docs to vault and prints a prominent warning — the run does not abort
  2. Running without `--partial-save` and failing tests still hard-aborts exactly as before (no behavior change)
  3. A syntax error causes a hard failure regardless of whether `--partial-save` is set
  4. Generated documentation for a partial save includes a visible "N/M test cases passed" note
  5. Batch mode summary output shows three distinct outcome states: full success, partial save, and full failure
**Plans**: 2 plans

Plans:
- [x] 02-01-PLAN.md — Core partial-save logic: flag, verify return type, workflow control flow, README banner
- [x] 02-02-PLAN.md — Batch path: BatchResult extension, three-state summary display

### Phase 3: Problem Caching
**Goal**: Users avoid a network round-trip to LeetCode when re-running a problem they have already scraped
**Depends on**: Phase 2
**Requirements**: CACHE-01, CACHE-02, CACHE-03, CACHE-04, CACHE-05, CACHE-06
**Success Criteria** (what must be TRUE):
  1. After running any problem once, a JSON file appears at `~/.cache/algo-atlas/problems/{slug}.json` containing the scraped data plus `fetched_at` and `cache_version` fields
  2. Re-running the same problem URL reads from the cache file and makes no network request to LeetCode
  3. Running with `--no-cache` forces a fresh scrape and re-caches the result, without touching or deleting other cached entries
  4. A cache entry older than the configured TTL (default 7 days) is treated as a miss — the tool re-scrapes and overwrites it
  5. `algo-atlas status` displays the cache directory path and the count of currently cached problems
**Plans**: 3 plans

Plans:
- [x] 03-01-PLAN.md — Add cache_ttl_days settings + conftest fixtures + RED tests for CACHE-01..06
- [x] 03-02-PLAN.md — Inline cache logic in scrape_problem + thread --no-cache through args/workflows/batch
- [ ] 03-03-PLAN.md — Add Cache section to `algo-atlas status` (CACHE-06)

### Phase 4: Update Mode
**Goal**: Users can re-generate and overwrite documentation for a problem that already exists in their vault
**Depends on**: Phase 3
**Requirements**: UPDATE-01, UPDATE-02, UPDATE-03, UPDATE-04, UPDATE-05
**Success Criteria** (what must be TRUE):
  1. Running `algo-atlas <url> <file> --update` overwrites the existing solution file and README in-place in the vault
  2. Running `--update` for a problem not present in the vault prints a clear error and exits immediately without modifying anything
  3. The git branch created by `--update` uses the `update/{number}-{slug}` prefix, distinct from `add/{number}-{slug}`
  4. `--update` does not open a pull request by default; adding `--pr` to the command opens one
**Plans**: TBD

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Non-Interactive Mode | 1/2 | Complete    | 2026-03-26 |
| 2. Partial Save | 2/2 | Complete   | 2026-04-04 |
| 3. Problem Caching | 2/3 | Complete    | 2026-06-09 |
| 4. Update Mode | 0/TBD | Not started | - |
