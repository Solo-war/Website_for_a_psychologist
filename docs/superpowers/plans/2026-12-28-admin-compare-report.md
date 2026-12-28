# Admin Cross-Patient Protocol Comparison & Unified PDF Report Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended for parallel Wave 2) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enable psychologists in `AdminAllResultsView.vue` to select any 2 protocols (same or different patients, preserving selection across filter/page changes), view them in `ProtocolCompare.vue`, and download a unified comparison PDF report.

**Architecture:** Lock the new `GET /api/admin/protocols/compare/report` contract in Wave 1 (Native). Execute 3 disjoint tracks in parallel in Wave 2: (A) backend PDF compare generator + route + pytest suite, (B) frontend API client + shared blob download helper + `ProtocolCompare.vue` extensions, and (C) `AdminAllResultsView.vue` cross-filter selection + compare wiring. Run full verification (`vitest`, `vite build`, `docker compose up --build -d`, `pytest`) in Wave 3 (Native).

**Tech Stack:** Python / FastAPI / ReportLab / Matplotlib / pytest (`backend/`), Vue 3 / Vite / Vitest / Vue Test Utils (`Psyhology/`).

**Spec:** [`docs/superpowers/specs/2026-12-28-admin-compare-report-design.md`](../specs/2026-12-28-admin-compare-report-design.md)

---

## Global Constraints

- Register `GET /api/admin/protocols/compare/report` **before** `GET /api/admin/protocols/{session_code}/report` in `backend/app/main.py` so `"compare"` is never matched as `session_code`.
- Enforce `require_admin` and reject `is_demo` protocols (`404 PROTOCOL_NOT_FOUND`), missing protocols (`404`), and `session_a == session_b` (`422 VALIDATION_ERROR`).
- Chronological ordering (`tested_at` → `saved_at` → `session_code`) in `generate_compare_protocol_report` must match `ProtocolCompare.vue` so Protocol A and Protocol B in the PDF match the UI.
- Recompute indices via `compute_indices(...)` from `measurements` (never trust stored `protocol.indices`).
- Keep `HistoryView.vue` patient comparison behavior unchanged (new `ProtocolCompare.vue` props default to `false`/`''`).
- Reuse `triggerBlobDownload` in `download.js` and existing `_FONT`/`FigureCanvasAgg` helpers in `services.py` — no duplicated PDF/blob plumbing.

## Review Focus

1. **FastAPI route shadowing:** Requesting `/api/admin/protocols/compare/report` must hit the compare handler, not `{session_code}` — pinned by endpoint tests in Task 2.
2. **Identical `session_a == session_b` or `is_demo` protocol:** Must return `422 VALIDATION_ERROR` and `404 PROTOCOL_NOT_FOUND` respectively — pinned in Task 2.
3. **Cross-filter selection persistence:** Selecting Ivanov's protocol, filtering to Petrov, selecting Petrov's protocol, and comparing must keep both items intact — pinned in Task 4.
4. **Different conditions or missing tables:** Both UI (`ProtocolCompare.vue`) and PDF must handle missing tables/`indices.available == False` with `'—'` (no `NaN` or crash) and show a non-blocking note when `conditions` differ — pinned in Tasks 2 & 3.
5. **Concurrent compare PDF requests:** Must use thread-safe `Figure` + `FigureCanvasAgg` — pinned in Task 2.

---

## Execution Waves (Native vs. Parallel Agents)

| Wave | Mode | Tasks | File Ownership (Conflict-Free) |
|---|---|---|---|
| **Wave 1** | **Native (Sequential)** | Task 1: Lock API Contract (`docs/mvp-contract.md`) | `docs/mvp-contract.md` |
| **Wave 2** | **Parallel (3 Subagents)** | **A (Task 2):** Backend compare PDF + route + tests<br>**B (Task 3):** Frontend `client.js`, `download.js`, `ProtocolCompare.vue` + specs<br>**C (Task 4):** `AdminAllResultsView.vue` cross-filter selection + spec | **A:** `backend/app/services.py`, `backend/app/main.py`, `backend/tests/test_compare_report.py`<br>**B:** `Psyhology/src/api/client.js`, `Psyhology/src/utils/download.js`, `Psyhology/src/components/ProtocolCompare.vue`, `client.spec.js`, `download.spec.js`, `ProtocolCompare.spec.js`<br>**C:** `Psyhology/src/components/AdminAllResultsView.vue`, `Psyhology/src/components/__tests__/AdminAllResultsView-compare.spec.js` |
| **Wave 3** | **Native (Sequential)** | Task 5: Full Integration Verification (`vitest`, `vite build`, `docker compose`, `pytest`) & Review | Full repo verification |

---

### Task 1: Document Admin Compare Report Endpoint in `docs/mvp-contract.md`

**Execution Mode:** **Native (Sequential — Wave 1)**

**Files:**
- Modify: `docs/mvp-contract.md:369-384`

**Interfaces:**
- Produces:
  - `GET /api/admin/protocols/compare/report?session_a=<code1>&session_b=<code2>` → `200 application/pdf`, `Content-Disposition: attachment; filename="compare_<codeA>_<codeB>.pdf"; filename*=UTF-8''...`, `Cache-Control: no-store`.
  - Errors: `401 UNAUTHENTICATED`, `403 FORBIDDEN`, `404 PROTOCOL_NOT_FOUND`, `422 VALIDATION_ERROR` (when `session_a == session_b`).

- [ ] **Step 1: Add `/api/admin/protocols/compare/report` to §5.10 table and note in `docs/mvp-contract.md`**

---

### Task 2: Backend Compare PDF Generator & Endpoint

**Execution Mode:** **Subagent A (`pro`, Parallel — Wave 2)**

**Files:**
- Modify: `backend/app/services.py`
- Modify: `backend/app/main.py`
- Create: `backend/tests/test_compare_report.py`

**Interfaces:**
- Consumes: `get_admin_protocol` from `app.admin_service`, `compute_indices`, `ensure_utc`, `STATUS_LABELS`, `_FONT`, `_FONT_BOLD`, `Figure` + `FigureCanvasAgg`.
- Produces:
  - `generate_compare_protocol_report(protocol_a: SavedProtocol, protocol_b: SavedProtocol) -> bytes` in `backend/app/services.py`.
  - `GET /api/admin/protocols/compare/report` in `backend/app/main.py` (placed **above** `/admin/protocols/{session_code}/report`).

- [ ] **Step 1: Write failing tests in `backend/tests/test_compare_report.py`**
  - `test_generate_compare_protocol_report_orders_chronologically_and_handles_missing_indices` (also tests 2 different subjects and `10` concurrent threads).
  - `test_admin_compare_report_endpoint_returns_pdf_for_two_patients` (asserts `200`, `application/pdf`, `Content-Disposition`, `Cache-Control: no-store`, `%PDF`).
  - `test_admin_compare_report_rejects_same_session_with_422`, `401` unauthenticated, `403` patient, `404` missing or `is_demo` protocol.
- [ ] **Step 2: Implement `generate_compare_protocol_report` in `backend/app/services.py`**
  - Sort pair chronologically (`ensure_utc(tested_at)` → `ensure_utc(saved_at)` → `session_code`).
  - Render Patient A vs Patient B metadata (`display_name`, `subject_code`, `session_code`, `protocol_code`, UTC date), conditions comparison note if different, 3-column metrics table (`Общее время`, `Ошибки`, `ЭР`, `ВР`, `ПУ`, `Таблица 1..5`) highlighting lower finite value, and paired Matplotlib bar chart (`Figure` + `FigureCanvasAgg`).
- [ ] **Step 3: Register `GET /api/admin/protocols/compare/report` in `backend/app/main.py`** (before `/admin/protocols/{session_code}/report`).
- [ ] **Step 4: Syntax-check (`py_compile`) and run `pytest` if Docker/venv available.**

---

### Task 3: Frontend API Client, Shared Download Helper & `ProtocolCompare.vue`

**Execution Mode:** **Subagent B (`pro`, Parallel — Wave 2)**

**Files:**
- Modify: `Psyhology/src/api/client.js`
- Modify: `Psyhology/src/utils/download.js`
- Modify: `Psyhology/src/components/ProtocolCompare.vue`
- Modify: `Psyhology/src/api/__tests__/client.spec.js`
- Modify: `Psyhology/src/utils/__tests__/download.spec.js`
- Modify: `Psyhology/src/components/__tests__/ProtocolCompare.spec.js`

**Interfaces:**
- Produces:
  - `getAdminCompareReport(sessionA: string, sessionB: string): Promise<Response>` in `client.js`.
  - `downloadCompareReportPdf({ sessionA, sessionB }): Promise<void>` in `download.js` (sharing `triggerBlobDownload` with `downloadProtocolReportPdf`).
  - `ProtocolCompare.vue` new optional props: `showSubjectMeta` (Boolean, default `false`), `canDownloadReport` (Boolean, default `false`), `isDownloadingReport` (Boolean, default `false`), `reportError` (String, default `''`), emit `'download-report'`, testids `compare-report-btn`, `compare-report-error`, `compare-conditions-diff`.

- [ ] **Step 1: Write failing tests in `client.spec.js`, `download.spec.js`, and `ProtocolCompare.spec.js`**
- [ ] **Step 2: Implement `getAdminCompareReport`, refactor `triggerBlobDownload` + `downloadCompareReportPdf`, and extend `ProtocolCompare.vue`**
- [ ] **Step 3: Run `npm --prefix Psyhology test -- src/api/__tests__/client.spec.js src/utils/__tests__/download.spec.js src/components/__tests__/ProtocolCompare.spec.js`**

---

### Task 4: Cross-Filter Two-Protocol Selection & Compare View in `AdminAllResultsView.vue`

**Execution Mode:** **Subagent C (`pro`, Parallel — Wave 2)**

**Files:**
- Modify: `Psyhology/src/components/AdminAllResultsView.vue`
- Create: `Psyhology/src/components/__tests__/AdminAllResultsView-compare.spec.js`

**Interfaces:**
- Consumes: `getAdminProtocol` (`@/api/client`), `downloadCompareReportPdf` (`@/utils/download`), `ProtocolCompare` (`@/components/ProtocolCompare.vue` with `showSubjectMeta`, `canDownloadReport`, `isDownloadingReport`, `reportError`, `@download-report`, `@back`).
- Produces: Test IDs `all-results-compare-toggle-btn`, `compare-bar`, `compare-chip-<session_code>`, `compare-remove-<session_code>`, `compare-run-btn`, `compare-cancel-btn`, `summary-compare-checkbox-<session_code>`.

- [ ] **Step 1: Write failing tests in `AdminAllResultsView-compare.spec.js`**
  - Cross-filter selection: select protocol 1 while unfiltered → filter to another patient → select protocol 2 → both chips persist → click `compare-run-btn` → `getAdminProtocol` called twice → `ProtocolCompare` renders with both `display_name`s and `compare-report-btn`.
  - Clicking `compare-report-btn` calls `downloadCompareReportPdf` and surfaces `compareReportError` on failure.
  - Clicking `compare-remove-<code1>` removes chip and lets another be chosen.
- [ ] **Step 2: Implement compare mode in `AdminAllResultsView.vue`**
  - Keep `selectedCompareItems` across `loadSummary`, filter changes, and pagination.
  - Guard `runCompare` with `compareRequestId`; clear `comparedProtocols` on `closeCompare` or `compare-cancel-btn`.
  - Render `<ProtocolCompare v-if="comparedProtocols" ... />` before detail view.
- [ ] **Step 3: Run `npm --prefix Psyhology test -- src/components/__tests__/AdminAllResultsView*.spec.js`**

---

### Task 5: Full Integration Verification & Docker Runtime Check

**Execution Mode:** **Native (Sequential — Wave 3)**

- [ ] **Step 1: Run full frontend suite & production build**
  - `npm --prefix Psyhology test`
  - `npm --prefix Psyhology run build`
- [ ] **Step 2: Rebuild Docker containers & run full backend `pytest`**
  - `docker compose up --build -d`
  - `docker compose exec -T backend pytest -v`
- [ ] **Step 3: Review diff and summarize results.**
