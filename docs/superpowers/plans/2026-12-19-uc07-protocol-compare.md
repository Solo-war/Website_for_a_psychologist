# UC-07: Patient Protocol Comparison Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:executing-plans` (Native — recommended here since tasks are sequential and small) or `superpowers:subagent-driven-development` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add side-by-side comparison of two saved protocols inside `HistoryView.vue` using the existing `GET /api/protocols/{session_code}` endpoint, with zero backend changes.

**Architecture:** Build a focused, reusable `ProtocolCompare.vue` presentation component that accepts two `ProtocolResponse` objects, orders them chronologically (`A` earlier, `B` later), renders a delta table (`total_duration_ms`, `total_errors`, `ЭР`, `ВР`, `ПУ`, and tables `1..5`) plus paired bar strips, and emits `back`. Wire selection state, `Promise.all` fetching, and race-condition guards into `HistoryView.vue`.

**Tech Stack:** Vue 3 (`<script setup>`), Vite, Vitest, Vue Test Utils (`Psyhology/`).

**Spec:** [`docs/superpowers/specs/2026-12-19-uc07-protocol-compare-design.md`](../specs/2026-12-19-uc07-protocol-compare-design.md)

---

## Global Constraints

- Do not modify backend endpoints or schemas; use existing `getProtocol(sessionCode)` from `Psyhology/src/api/client.js`.
- Use existing formatting helpers (`formatDateTime`, `formatSeconds`) from `Psyhology/src/utils/format.js`.
- All UI labels, empty/disabled hints, and error messages must be in Russian.
- Every interactive element must have a stable `data-testid` attribute matching existing `HistoryView.vue` conventions.

## Review Focus

1. **One protocol has `indices.available === false` or missing table measurement:** Delta cells for `ЭР`/`ВР`/`ПУ` or that table must render `'—'` without throwing `NaN` — pinned in Task 1.
2. **Equal `tested_at` timestamps or reversed selection order:** Chronological sorting must remain deterministic (tie-break by `saved_at` then `protocol_code`) — pinned in Task 1.
3. **One of the two `getProtocol` calls fails or session expires (`401`):** Error banner renders in `HistoryView`, loading state resets, and `ProtocolCompare` does not open half-populated — pinned in Task 2.
4. **User switches page or clicks Refresh while compare fetch is in flight:** `compareRequestId` discards stale `Promise.all` results and resets selection — pinned in Task 2.
5. **User has `< 2` saved protocols in history:** Compare toggle is disabled/inactive so user cannot enter a dead-end selection mode — pinned in Task 2.

---

### Task 1: Create `ProtocolCompare.vue` Presentation Component

**Files:**
- Create: `Psyhology/src/components/ProtocolCompare.vue`
- Test: `Psyhology/src/components/__tests__/ProtocolCompare.spec.js`

**Interfaces:**
- Consumes: `formatDateTime`, `formatSeconds` from `@/utils/format`.
- Produces:
  - Component `ProtocolCompare.vue` with props `{ protocolA: Object (required), protocolB: Object (required) }` and emit `['back']`.
  - Test IDs: `protocol-compare`, `compare-back-btn`, `compare-row-total-duration`, `compare-row-total-errors`, `compare-row-er`, `compare-row-vr`, `compare-row-pu`, `compare-row-table-1`..`5`.

- [ ] **Step 1: Write the failing test in `Psyhology/src/components/__tests__/ProtocolCompare.spec.js`**
  - Test 1: Given two `ProtocolResponse` objects (with `B` earlier than `A` in props), renders earlier as `Протокол A` and later as `Протокол B`, and computes `B - A` deltas for total duration (`-12.40 с`), total errors (`-2`), `ЭР`, `ВР`, `ПУ`, and tables `1..5`.
  - Test 2: Given one protocol with `indices: { available: false }` and missing table `5`, renders `'—'` for unavailable deltas without `NaN`.
  - Test 3: Clicking `[data-testid="compare-back-btn"]` emits `'back'`.
- [ ] **Step 2: Run test to verify it fails**
  - Run: `npm --prefix Psyhology test -- src/components/__tests__/ProtocolCompare.spec.js`
  - Expected: FAIL (`ProtocolCompare.vue` does not exist).
- [ ] **Step 3: Implement `Psyhology/src/components/ProtocolCompare.vue`**
  - Sort `[props.protocolA, props.protocolB]` chronologically by `tested_at` (tie-break `saved_at`, then `session_code`).
  - Build computed rows for `Общее время`, `Ошибки`, `ЭР`, `ВР`, `ПУ`, and `Таблица 1`..`Таблица 5` with formatted values, signed delta (`+` / `-`), and semantic class (`delta-better` when time/errors decrease, `delta-worse` when they increase, `delta-neutral` for `ВР`/`ПУ` or zero).
  - Render paired horizontal bar comparison for tables `1..5` scaled to `max(t1..t5)`.
- [ ] **Step 4: Run test to verify it passes**
  - Run: `npm --prefix Psyhology test -- src/components/__tests__/ProtocolCompare.spec.js`
  - Expected: PASS.
- [ ] **Step 5: Commit**
  - `git add Psyhology/src/components/ProtocolCompare.vue Psyhology/src/components/__tests__/ProtocolCompare.spec.js && git commit -m "feat(ui): add ProtocolCompare component for UC-07"`

---

### Task 2: Integrate Compare Mode & Selection into `HistoryView.vue`

**Files:**
- Modify: `Psyhology/src/components/HistoryView.vue`
- Test: `Psyhology/src/components/__tests__/HistoryView-compare.spec.js`

**Interfaces:**
- Consumes: `ProtocolCompare` from `@/components/ProtocolCompare.vue`, `getProtocol` from `@/api/client`.
- Produces:
  - Test IDs in `HistoryView.vue`: `history-compare-toggle-btn`, `compare-bar`, `compare-selected-count`, `compare-run-btn`, `compare-cancel-btn`, `compare-checkbox-<session_code>`.

- [ ] **Step 1: Write the failing test in `Psyhology/src/components/__tests__/HistoryView-compare.spec.js`**
  - Test 1: With `< 2` items (`total: 1`), `[data-testid="history-compare-toggle-btn"]` is disabled.
  - Test 2: With `>= 2` items, entering compare mode, selecting 2 rows (verifying a 3rd row checkbox is disabled while 2 are selected), and clicking `[data-testid="compare-run-btn"]` calls `getProtocol` twice in parallel and renders `[data-testid="protocol-compare"]`. Clicking `compare-back-btn` returns to the list.
  - Test 3: If one of the two `getProtocol` calls rejects, `[data-testid="protocol-compare"]` is NOT rendered and `[data-testid="protocol-detail-error"]` shows the error message.
  - Test 4: Switching page / calling `loadProtocols` while compare `Promise.all` is pending discards the stale compare result.
- [ ] **Step 2: Run test to verify it fails**
  - Run: `npm --prefix Psyhology test -- src/components/__tests__/HistoryView-compare.spec.js`
  - Expected: FAIL (`history-compare-toggle-btn` not found).
- [ ] **Step 3: Update `Psyhology/src/components/HistoryView.vue`**
  - Add state: `isCompareMode = ref(false)`, `selectedCompareCodes = ref([])`, `comparedProtocols = ref(null)`, `isLoadingCompare = ref(false)`, and `let compareRequestId = 0`.
  - In `loadProtocols`, `openProtocol`, and `closeCompare`: increment `compareRequestId` and reset `isLoadingCompare` / `comparedProtocols`; in `loadProtocols`, exit compare mode and clear `selectedCompareCodes`.
  - Add `toggleCompareMode()`, `toggleCompareSelection(sessionCode)` (caps at 2), and `runCompare()` using `await Promise.all([getProtocol(a), getProtocol(b)])`.
  - Render `<ProtocolCompare v-if="comparedProtocols" :protocol-a="comparedProtocols[0]" :protocol-b="comparedProtocols[1]" @back="closeCompare" />` before the `v-else-if="selectedProtocol"` detail view.
- [ ] **Step 4: Run tests to verify they pass**
  - Run: `npm --prefix Psyhology test -- src/components/__tests__/HistoryView*.spec.js src/components/__tests__/ProtocolCompare.spec.js`
  - Expected: PASS.
- [ ] **Step 5: Commit**
  - `git add Psyhology/src/components/HistoryView.vue Psyhology/src/components/__tests__/HistoryView-compare.spec.js && git commit -m "feat(history): integrate UC-07 two-protocol comparison mode"`

---

### Task 3: Update Contract Doc & Run Full Frontend Verification

**Files:**
- Modify: `docs/mvp-contract.md:12-13`

- [ ] **Step 1: Update `docs/mvp-contract.md`**
  - Note that `UC-07` (сравнение двух сохранённых протоколов пациента в истории тестирований) is implemented on the frontend via `GET /api/protocols/{session_code}`.
- [ ] **Step 2: Run full frontend test suite & build**
  - Run: `npm --prefix Psyhology test`
  - Run: `npm --prefix Psyhology run build`
  - Expected: All Vitest specs pass and Vite build succeeds cleanly.
- [ ] **Step 3: Commit**
  - `git add docs/mvp-contract.md && git commit -m "docs: mark UC-07 protocol comparison as implemented"`
