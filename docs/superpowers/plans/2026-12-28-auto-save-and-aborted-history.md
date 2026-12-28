# Auto-Save Completed/Aborted Sessions & Admin Status Filters Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended for parallel Wave 2) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Automatically save every `completed` and explicitly `aborted` test session to `saved_protocols` in the same DB transaction, remove manual save UI from `ResultView.vue`, show real status badges across patient/admin views, and add `include_completed` / `include_aborted` toggles to `GET /api/admin/protocols/summary` and `AdminAllResultsView.vue`.

**Architecture:** Lock DB/API contract in Wave 1 (Native). Execute 3 disjoint tracks in parallel in Wave 2: (A) Alembic `0005` + backend models/schemas/services/routes + backend pytest updates, (B) frontend API client + `ResultView.vue` / `HistoryView.vue` / `App.vue` + their specs, and (C) `AdminResultsView.vue` + `AdminAllResultsView.vue` status badges & filters + their specs. Verify everything end-to-end in Wave 3 (Native: `vitest`, `vite build`, `docker compose up --build -d`, `pytest`).

**Tech Stack:** Python / FastAPI / SQLAlchemy 2 / Alembic / pytest (`backend/`), Vue 3 / Vite / Vitest / Vue Test Utils (`Psyhology/`), PostgreSQL 16.

**Spec:** [`docs/superpowers/specs/2026-12-28-auto-save-and-aborted-history-design.md`](../specs/2026-12-28-auto-save-and-aborted-history-design.md)

---

## Global Constraints

- Abandoned `in_progress` sessions must **NOT** be saved to `saved_protocols` or shown in history.
- Use `op.batch_alter_table("saved_protocols")` in Alembic migration `0005` so both PostgreSQL and SQLite tests succeed.
- Keep `include_completed: bool = True` and `include_aborted: bool = False` defaults on `GET /api/admin/protocols/summary` for backward compatibility.
- When both `include_completed=true` and `include_aborted=true`, compute `averages` across **all** matched rows (skipping `None` for missing tables / unavailable indices).
- When both are `false`, return `total=0, items=[], averages=AdminProtocolAverages()` immediately.
- Never hardcode `status="completed"` or `status_label="Завершён"` when building protocol responses/badges.

## Review Focus

1. **Atomicity of auto-save:** If table 5 or abort fails to commit, neither the session status change nor the `saved_protocols` row is persisted — same DB transaction in Task 2.
2. **Idempotent retry of table 5 or abort:** Re-sending table 5 / abort must NOT raise a unique constraint error on `saved_protocols` — handled via existing retry checks + `_upsert_saved_protocol` in Task 2.
3. **Both status filters disabled in «Все результаты»:** Must return empty state cleanly without error or stale averages — pinned in Tasks 2 & 4.
4. **Aborted session with 0 completed tables:** Must auto-save to `saved_protocols` with `measurements=[]`, `total_duration_ms=0`, `indices.available=False`, and render cleanly in `ResultView`, `HistoryView`, `AdminResultsView`, `AdminAllResultsView`, and PDF reports — pinned in Tasks 2, 3, & 4.
5. **Alembic `0005` upgrade/downgrade on SQLite & PostgreSQL:** Must succeed cleanly without breaking existing `0003`/`0004` tests — pinned in Task 2.

---

## Execution Waves (Native vs. Parallel Agents)

| Wave | Mode | Tasks | File Ownership (Conflict-Free) |
|---|---|---|---|
| **Wave 1** | **Native (Sequential)** | Task 1: Update `docs/mvp-contract.md` | `docs/mvp-contract.md` |
| **Wave 2** | **Parallel (3 Subagents)** | **A (Task 2):** Migration `0005` + backend models/schemas/services/admin_service/main + backend tests<br>**B (Task 3):** `client.js`, `ResultView.vue`, `HistoryView.vue`, `App.vue` + their specs<br>**C (Task 4):** `AdminResultsView.vue`, `AdminAllResultsView.vue` + their specs | **A:** `backend/**`<br>**B:** `Psyhology/src/api/client.js`, `ResultView.vue`, `HistoryView.vue`, `App.vue`, `client.spec.js`, `ResultView.spec.js`, `HistoryView*.spec.js`, `AppTabPreservation.spec.js`, `AppHelpTab.spec.js`<br>**C:** `AdminResultsView.vue`, `AdminAllResultsView.vue`, `AdminAllResultsView*.spec.js`, `AdminViews-report.spec.js` |
| **Wave 3** | **Native (Sequential)** | Task 5: `vitest`, `vite build`, `docker compose up --build -d` (runs `alembic upgrade head`), `pytest -v` | Full repo verification |

---

### Task 1: Update `docs/mvp-contract.md`

**Execution Mode:** **Native (Sequential — Wave 1)**

**Files:**
- Modify: `docs/mvp-contract.md`

- [ ] **Step 1:** Update §2 (auto-save on `completed` and `aborted`), §3.4 (`status IN ('completed', 'aborted')`), §5.7 (`POST /api/protocols` idempotent compatibility), §5.10 (`include_completed` default `true`, `include_aborted` default `false`, combined averages), and §7 acceptance criteria.

---

### Task 2: Backend Auto-Save, Alembic `0005` & Summary Status Filters

**Execution Mode:** **Subagent A (`pro`, Parallel — Wave 2)**

**Files:**
- Create: `backend/alembic/versions/0005_allow_aborted_saved_protocols.py`
- Modify: `backend/app/models.py`
- Modify: `backend/app/schemas.py`
- Modify: `backend/app/services.py`
- Modify: `backend/app/admin_service.py`
- Modify: `backend/app/main.py`
- Modify: `backend/tests/test_api.py`, `backend/tests/test_auth_and_admin.py`

**Interfaces:**
- Produces:
  - `saved_protocols.status` allows `'completed'` and `'aborted'`.
  - `record_session_table` (table 5) & `abort_test_session` auto-create `SavedProtocol` in the same DB transaction (`session.saved_protocol` is non-None → `is_saved=True`).
  - `ProtocolResponse.status`, `ProtocolListItem.status`, `AdminProtocolSummaryItem.status` accept `Literal["completed", "aborted"]`, with `status_label` and `tables_completed`.
  - `GET /api/admin/protocols/summary` accepts `include_completed: bool = True` and `include_aborted: bool = False`.

- [ ] **Step 1:** Create Alembic migration `0005_allow_aborted_saved_protocols.py` (`revises: 0004_backfill_protocol_indices`) using `op.batch_alter_table("saved_protocols")` to change `ck_saved_protocols_status` to `status IN ('completed', 'aborted')`.
- [ ] **Step 2:** Update `models.py`, `schemas.py`, `services.py` (extract `_build_saved_protocol_model` / auto-save in `record_session_table` on table 5 and in `abort_test_session`, allow `aborted` in `save_session_protocol`), `admin_service.py` (filter `include_completed`/`include_aborted`, return empty on both `False`, populate `status`/`status_label`/`tables_completed`), and `main.py` (remove hardcoded `"completed"`, add `include_completed`/`include_aborted` query params).
- [ ] **Step 3:** Update `backend/tests/test_api.py` (auto-save on completion and on abort incl. 0 tables, `is_saved=True`, idempotent retries) and `backend/tests/test_auth_and_admin.py` (summary status filters: default completed-only, both enabled, aborted-only, both disabled). Also test `alembic 0005` upgrade/downgrade.
- [ ] **Step 4:** Verify syntax with `compile(...)` and run `pytest` in ephemeral Docker container (or note for Wave 3).

---

### Task 3: Frontend Auto-Save `ResultView`, Real Badges in `HistoryView` & API Params

**Execution Mode:** **Subagent B (`pro`, Parallel — Wave 2)**

**Files:**
- Modify: `Psyhology/src/api/client.js`
- Modify: `Psyhology/src/components/ResultView.vue`
- Modify: `Psyhology/src/components/HistoryView.vue`
- Modify: `Psyhology/src/App.vue`
- Modify: `Psyhology/src/api/__tests__/client.spec.js`, `ResultView.spec.js`, `HistoryView*.spec.js`, `AppTabPreservation.spec.js`, `AppHelpTab.spec.js`

- [ ] **Step 1:** Add `includeCompleted = true` and `includeAborted = false` to `getAdminProtocolsSummary` in `client.js` (appending `include_completed` and `include_aborted` query params).
- [ ] **Step 2:** Update `ResultView.vue`: remove manual «Сохранить» button, `saveProtocol` call, `saveError`, and `aborted-save-notice`. Show a clean auto-saved confirmation panel (`[data-testid="auto-saved-notice"]`) with **«Открыть историю»** button (`@click="emit('open-history')"`).
- [ ] **Step 3:** Update `HistoryView.vue`: render `badge-aborted` vs `badge-completed` using `status === 'aborted'` and real `status_label` in both list and detail view; update empty-history text (remove mention of manual «Сохранить»).
- [ ] **Step 4:** Update `App.vue`: when `handleSessionFinished(session)` runs, bump `historyKey` if user is currently on `history` so history reflects the auto-saved session immediately (remove dead manual-save dependency if unused).
- [ ] **Step 5:** Update specs (`ResultView.spec.js`, `client.spec.js`, `AppTabPreservation.spec.js`, `HistoryView.spec.js`).

---

### Task 4: Admin Status Badges & `include_completed` / `include_aborted` Filters

**Execution Mode:** **Subagent C (`pro`, Parallel — Wave 2)**

**Files:**
- Modify: `Psyhology/src/components/AdminResultsView.vue`
- Modify: `Psyhology/src/components/AdminAllResultsView.vue`
- Modify: `Psyhology/src/components/__tests__/AdminAllResultsView.spec.js`
- Modify: `Psyhology/src/components/__tests__/AdminAllResultsView-compare.spec.js`
- Modify: `Psyhology/src/components/__tests__/AdminViews-report.spec.js`

- [ ] **Step 1:** Update `AdminResultsView.vue`: render `badge-aborted` vs `badge-completed` and real `status_label` in both list and detail view.
- [ ] **Step 2:** Update `AdminAllResultsView.vue`:
  - Add `includeCompleted = ref(true)` and `includeAborted = ref(false)`.
  - Add checkboxes `[data-testid="filter-include-completed"]` (**«Завершённые»**) and `[data-testid="filter-include-aborted"]` (**«Прерванные»**) in the filters bar.
  - Pass `includeCompleted` and `includeAborted` to `getAdminProtocolsSummary(...)` and reset them to `true` / `false` in `resetFilters()`.
  - Display status badge (`Завершён` / `Прерван`) on each summary row (plus `tables_completed/5` for aborted rows).
- [ ] **Step 3:** Update `AdminAllResultsView.spec.js` (testing default params `includeCompleted: true, includeAborted: false`, toggling both checkboxes, empty state when both false, and aborted status badge).

---

### Task 5: Full Integration Verification & Docker Rebuild

**Execution Mode:** **Native (Sequential — Wave 3)**

- [ ] **Step 1:** Run `npm --prefix Psyhology test` and `npm --prefix Psyhology run build`.
- [ ] **Step 2:** Run `docker compose up --build -d` (applies Alembic `0005` on PostgreSQL) and `docker compose exec -T backend pytest -v`.
- [ ] **Step 3:** Summarize results.
