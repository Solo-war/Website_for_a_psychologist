# Project Audit Fixes & Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended for parallel waves below) or `superpowers:executing-plans` (Native) to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix all verified bugs, inconsistencies, race conditions, dead code, and test gaps across the Schulte Tables (`PsyhologyBot`) backend, frontend, contract docs, and test suites using a conflict-free mix of sequential (Native) and parallel (subagent) execution waves.

**Architecture:** Lock the UC-11 API/contract and shared function signatures first in Wave 1 (Native). Execute backend report fixes, frontend API/download helpers, and backend auth/error/DB hardening in parallel across disjoint files in Wave 2. Apply frontend component fixes in parallel across disjoint Vue components in Wave 3, then run full integration verification in Wave 4 (Native).

**Tech Stack:** Python / FastAPI / SQLAlchemy 2 / Alembic / ReportLab / Matplotlib / pytest (`backend/`), Vue 3 / Vite / Vitest / Vue Test Utils (`Psyhology/`), PostgreSQL 16, Docker Compose, Playwright (`tests/e2e/`).

**Spec:** [`docs/mvp-contract.md`](../../mvp-contract.md) (plus audit findings from 2026-12-19 across backend, frontend, and test suites).

---

## Global Constraints

- Do not break existing database schemas or rewrite already-applied Alembic migrations (`0001`–`0004`).
- Keep `COPY tests ./tests` in `backend/Dockerfile` so `docker compose exec -T backend pytest -v` (documented in `README.md:87`) continues to work.
- All backend API error responses must use the unified envelope `{"error": {"code": ..., "message": ...}}` (`docs/mvp-contract.md` §6).
- All API responses under `/api/` must include `Cache-Control: no-store` (`docs/mvp-contract.md` §5.2).
- `ЭР`, `ВР`, `ПУ` indices must be computed from saved `measurements` via `compute_indices(...)` rather than trusting stored `protocol.indices` JSON (`docs/mvp-contract.md` §5.9).
- All user-facing status labels and error messages must be localized in Russian (e.g., `STATUS_LABELS["completed"] == "Завершён"`).

## Review Focus

1. **Concurrent PDF report requests under FastAPI sync threadpool:** Calling global `matplotlib.pyplot` concurrently can corrupt or cross-contaminate charts — pinned by a multi-threaded test in Task 2.
2. **Protocol report with unsorted measurements, `indices.available == False`, or empty `measurements`:** Must not crash, invert chart bars, or overflow the A4 page — pinned by tests in Task 2.
3. **Expired session (`HTTP 401`) during PDF report download:** `getProtocolReport` must invoke `unauthorizedHandler` and throw `ApiError` instead of silently failing — pinned by tests in Task 3.
4. **Failed PDF download inside protocol detail view:** All three detail views (`HistoryView`, `AdminResultsView`, `AdminAllResultsView`) must visibly show the error inside `v-if="selectedProtocol"` — pinned by tests in Task 5.
5. **Failed abort network call in `TestRunner.vue`:** User must be able to click `"Повторить прерывание"` again instead of being permanently locked — pinned by tests in Task 6.

---

## Execution Waves (Native vs. Multi-Agent Parallelization)

| Wave | Mode | Tasks | File Ownership (Conflict-Free) |
|---|---|---|---|
| **Wave 1** | **Native (Sequential)** | Task 1: Contract Alignment (`UC-11`) | `docs/mvp-contract.md` |
| **Wave 2** | **Parallel (3 Subagents)** | Task 2: Backend PDF Report Hardening & Tests<br>Task 3: Frontend API Client & Download Helper<br>Task 4: Backend Auth, Errors, DB & Dockerfile | **A:** `backend/app/services.py`, `backend/app/main.py`, `backend/tests/test_report_*.py`<br>**B:** `Psyhology/src/api/client.js`, `Psyhology/src/utils/format.js`, `Psyhology/src/utils/download.js`, their specs<br>**C:** `backend/app/errors.py`, `backend/app/auth_service.py`, `backend/app/db.py`, `backend/Dockerfile` |
| **Wave 3** | **Parallel (2 Subagents)** *(depends on Task 3)* | Task 5: Frontend Report Views & Race Conditions<br>Task 6: `TestRunner`, `ResultView`, `AdminPatientsView`, `ProtocolPagination` | **D:** `HistoryView.vue`, `AdminResultsView.vue`, `AdminAllResultsView.vue`, `*report*.spec.js`<br>**E:** `TestRunner.vue`, `ResultView.vue`, `AdminPatientsView.vue`, `ProtocolPagination.vue`, their specs |
| **Wave 4** | **Native (Sequential)** *(depends on Waves 2–3)* | Task 7: Full Verification & E2E Cleanup | `tests/e2e/test_mvp_uc01_uc04.py`, full `pytest` + `vitest` + `vite build` |

---

## Consistency & Effectiveness Audit — Intentionally Deferred / Rejected Items

To keep this plan focused, effective, and free of unnecessary churn, the following audit items are **explicitly NOT changed** here:

- **Removing `COPY tests ./tests` from `backend/Dockerfile`:** Rejected for now because `README.md:87` explicitly relies on `docker compose exec -T backend pytest -v`. Revisit only when introducing a separate production multi-stage Dockerfile.
- **Rewriting Alembic migrations `0001`–`0004`:** Rejected because modifying applied migrations causes drift on existing databases. Any new index (`saved_protocols.subject_id`, `saved_protocols.saved_at`, `test_sessions.subject_id`) or check constraint (`aborted_at_table_number BETWEEN 1 AND 5`) belongs in a **new** migration `0005` only if query volume warrants it.
- **Upgrading `scrypt` hash format / `ADMIN_PASSWORD` / `COOKIE_SECURE` defaults:** Keep local dev Compose defaults intact; handle deployment secrets and dual-format scrypt migration as a dedicated security hardening PR.
- **Splitting monolithic `tests/e2e/test_mvp_uc01_uc04.py`:** Low value right now compared to fixing actual bugs; only remove dead code and add targeted assertions in Task 7.
- **`nginx.conf` gzip / cache headers / security headers:** Operational polish; defer to deployment hardening.
- **Consolidating `App.vue` `v-show` vs `v-if` tab lifecycle:** Intentional trade-off (preserving `TestRunner`/`ResultView` and `AdminPatientsView` credential card state); keep as-is.
- **Timezone mismatch in detail views (`UTC` vs local browser time):** Minor UI nuance; explicitly decide product preference before changing.

---

### Task 1: Align MVP Contract with Implemented UC-11 Endpoints

**Execution Mode:** **Native (Sequential — Wave 1)**

**Files:**
- Modify: `docs/mvp-contract.md:12-13, 353-376, 392-406`

**Interfaces:**
- Produces (contract locked for Tasks 2, 3, and 5):
  - `GET /api/protocols/{session_code}/report` → `200 application/pdf` with `Content-Disposition: attachment; filename="report_<protocol_code>.pdf"; filename*=UTF-8''...` and `Cache-Control: no-store`. Errors: `401 UNAUTHENTICATED`, `403 FORBIDDEN`, `404 PROTOCOL_NOT_FOUND`.
  - `GET /api/admin/protocols/{session_code}/report` → same headers/media type; requires `admin` role. Errors: `401 UNAUTHENTICATED`, `403 FORBIDDEN`, `404 PROTOCOL_NOT_FOUND`.
  - PDF report uses `STATUS_LABELS[protocol.status]`, `ensure_utc(...)` timestamps, sorted measurements in both table and chart, and recomputed `compute_indices(measurements)`.

- [ ] **Step 1: Update `docs/mvp-contract.md`**
  - Line 12–13: move `UC-11` from deferred list to implemented list.
  - Section 5.9 / 5.10: document `GET /api/protocols/{session_code}/report` and `GET /api/admin/protocols/{session_code}/report` with headers and error codes.
- [ ] **Step 2: Commit**
  - `git add docs/mvp-contract.md && git commit -m "docs: document UC-11 PDF report endpoints in MVP contract"`

---

### Task 2: Harden Backend PDF Report Generation & Tests

**Execution Mode:** **Subagent A (Parallel — Wave 2)**

**Files:**
- Modify: `backend/app/services.py:1-52, 445-563`
- Modify: `backend/app/main.py:336-375`
- Delete: `backend/tests/test_report_deps.py`
- Modify: `backend/tests/test_report_service.py`
- Modify: `backend/tests/test_report_patient_endpoint.py`
- Modify: `backend/tests/test_report_admin_endpoint.py`

**Interfaces:**
- Consumes: `STATUS_LABELS` from `app.schemas`, `compute_indices`, `ensure_utc` from `app.services`, contract from Task 1.
- Produces: `generate_protocol_report(protocol: SavedProtocol, subject: Subject) -> bytes` (pure rendering function — no duplicate DB lookup!).

- [ ] **Step 1: Write/update failing tests**
  - `test_report_service.py`:
    - Test `generate_protocol_report(protocol, subject)` directly with closed DB session (`with db_module.SessionLocal() as db:`), removing unused `client` fixture.
    - Fix fixture math to match contract (`117600`, `er=23.52`, `vr=1.04`, `pu=0.99`).
    - Add tests for: unsorted measurements, `indices.available == False`, empty `measurements`, and 10 concurrent threads calling `generate_protocol_report` without raising or corrupting output.
  - `test_report_patient_endpoint.py` & `test_report_admin_endpoint.py`:
    - Remove unused import (`settings`), unused var (`other`), and redundant f-strings.
    - Assert `Content-Disposition` contains `attachment` and `report_`, and `Cache-Control == "no-store"`.
    - Add `401 UNAUTHENTICATED`, `403 FORBIDDEN` (wrong owner / wrong role), and `404 PROTOCOL_NOT_FOUND` checks asserting `response.json()["error"]["code"]`.
- [ ] **Step 2: Run tests to verify they fail**
  - `pytest backend/tests/test_report_service.py backend/tests/test_report_patient_endpoint.py backend/tests/test_report_admin_endpoint.py -v`
- [ ] **Step 3: Implement fixes in `backend/app/services.py` and `backend/app/main.py`**
  - Move all imports to top of `services.py` (PEP 8); log a warning via `logging.getLogger(__name__)` if `DejaVuSans.ttf` cannot be loaded.
  - Change signature to `generate_protocol_report(protocol: SavedProtocol, subject: Subject) -> bytes`.
  - Use `STATUS_LABELS.get(protocol.status, protocol.status)` instead of raw `protocol.status`.
  - Wrap `protocol.tested_at` and `protocol.saved_at` with `ensure_utc(...)`.
  - Sort `measurements` once before rendering both the table and the chart.
  - Recompute indices with `compute_indices([TableMeasurement.model_validate(item) for item in sorted_measurements])` instead of trusting `protocol.indices`.
  - Add a `y` page-break guard (`if y < margin + 55 * mm: c.showPage(); y = height - margin`) before drawing the chart.
  - Replace global `matplotlib.pyplot` with `from matplotlib.figure import Figure` and `from matplotlib.backends.backend_agg import FigureCanvasAgg`.
  - In `main.py`: remove redundant DB lookups in both report routes, use `protocol.subject` in `admin_protocol_report` (raising `404` if `None`), and keep existing `StreamingResponse` headers.
  - Delete redundant `backend/tests/test_report_deps.py`.
- [ ] **Step 4: Run tests to verify they pass**
  - `pytest backend/tests/test_report_service.py backend/tests/test_report_patient_endpoint.py backend/tests/test_report_admin_endpoint.py -v`
- [ ] **Step 5: Commit**
  - `git add backend/app/services.py backend/app/main.py backend/tests/test_report_*.py && git commit -m "fix(report): make PDF generation thread-safe, consistent, and avoid duplicate queries"`

---

### Task 3: Fix Frontend API Client `getProtocolReport` & Add Shared Download Helper

**Execution Mode:** **Subagent B (Parallel — Wave 2)**

**Files:**
- Modify: `Psyhology/src/api/client.js:38-120, 356-370`
- Modify: `Psyhology/src/utils/format.js:6-11`
- Create: `Psyhology/src/utils/download.js`
- Modify: `Psyhology/src/api/__tests__/client.spec.js:61-75`
- Modify: `Psyhology/src/utils/__tests__/format.spec.js`

**Interfaces:**
- Consumes: contract from Task 1.
- Produces:
  - `getProtocolReport(sessionCode, isAdmin = false): Promise<Response>` — routes through the shared `request()` (or shared auth-aware `fetchWithAuth()` inside `client.js`) so HTTP `401` triggers `unauthorizedHandler` (respecting `authVersion`), `!response.ok` throws `ApiError`, and network errors throw `ApiError` with `code: 'NETWORK_ERROR'`.
  - `downloadProtocolReportPdf({ sessionCode, isAdmin = false, protocolCode = '' }): Promise<void>` in `Psyhology/src/utils/download.js` — calls `getProtocolReport`, creates Blob URL, triggers anchor download with filename from `Content-Disposition` (fallback `report_${protocolCode || sessionCode}.pdf`), and defers `URL.revokeObjectURL(url)` with `setTimeout(..., 1000)`.
  - `formatSeconds(durationMs)` in `Psyhology/src/utils/format.js` guards with `Number.isFinite(durationMs)`.

- [ ] **Step 1: Write failing tests**
  - `client.spec.js`: assert `getProtocolReport` URL-encodes `sessionCode`, invokes `unauthorizedHandler` on HTTP `401`, throws `ApiError` with backend `error.code`/`error.message` on `!response.ok`, and throws `NETWORK_ERROR` on rejected `fetch`.
  - `format.spec.js`: assert `formatSeconds(Infinity)` / `formatSeconds(-Infinity)` / `formatSeconds(NaN)` return `'—'`.
- [ ] **Step 2: Run tests to verify they fail**
  - `npm --prefix Psyhology test -- src/api/__tests__/client.spec.js src/utils/__tests__/format.spec.js`
- [ ] **Step 3: Implement `client.js`, `download.js`, and `format.js`**
- [ ] **Step 4: Run tests to verify they pass**
  - `npm --prefix Psyhology test -- src/api/__tests__/client.spec.js src/utils/__tests__/format.spec.js`
- [ ] **Step 5: Commit**
  - `git add Psyhology/src/api/ Psyhology/src/utils/ && git commit -m "fix(frontend): route PDF report through shared auth/error handler and extract download helper"`

---

### Task 4: Harden Backend Auth Locking, Error Envelope, DB Init & Dockerfile PID 1

**Execution Mode:** **Subagent C (Parallel — Wave 2)**

**Files:**
- Modify: `backend/app/errors.py:31-60`
- Modify: `backend/app/auth_service.py:29-55`
- Modify: `backend/app/db.py:26, 54, 82-98, 109-136`
- Modify: `backend/Dockerfile:20`
- Modify: `backend/tests/test_auth_and_admin.py` (or add focused assertions)

**Interfaces:**
- Consumes: none.
- Produces:
  - Unified JSON error envelope for Starlette `HTTPException` (`404`, `405`, etc.) in `errors.py`.
  - Lock-free password verification in `authenticate_user` (verify scrypt hash *before* acquiring row lock for session creation).
  - Non-root? Note: keep `Dockerfile` user change minimal/tested — focus on adding `exec` before `uvicorn` in `CMD` so `SIGTERM` is forwarded cleanly.

- [ ] **Step 1: Write failing tests**
  - Assert `GET /api/does-not-exist` returns `404` with `{"error": {"code": ..., "message": ...}}` (not `{"detail": "Not Found"}`).
  - Assert `POST /api/health` returns `405` with unified `{"error": ...}` envelope.
  - Assert `sync_admin_user` raises a clear `RuntimeError` (not raw `IntegrityError`) if `ADMIN_USERNAME` collides with an existing patient account.
- [ ] **Step 2: Run tests to verify they fail**
  - `pytest backend/tests/test_auth_and_admin.py -v`
- [ ] **Step 3: Implement fixes**
  - `errors.py`: register `@app.exception_handler(StarletteHTTPException)` returning unified envelope (`code = "HTTP_" + str(exc.status_code)` or mapped `"NOT_FOUND"` / `"METHOD_NOT_ALLOWED"`).
  - `auth_service.py`: remove `with_for_update` before `verify_password`; run a dummy scrypt verify when `user is None` to avoid timing enumeration; handle `user.subject is None` / `is_demo` cleanly in the archive error message.
  - `db.py`: simplify `:memory:` check, add `-> None` annotation to `sync_admin_user`, raise clear `RuntimeError` on username collision with a patient account, guard `init_db(max_retries=0)` with `ValueError`.
  - `Dockerfile`: change line 20 to `CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]`.
- [ ] **Step 4: Run tests to verify they pass**
  - `pytest backend/tests/test_auth_and_admin.py backend/tests/test_config.py backend/tests/test_api.py -v`
- [ ] **Step 5: Commit**
  - `git add backend/app/errors.py backend/app/auth_service.py backend/app/db.py backend/Dockerfile backend/tests/test_auth_and_admin.py && git commit -m "fix(backend): unify HTTPException envelope, avoid lock during scrypt, and exec uvicorn"`

---

### Task 5: Fix Frontend Report Detail Views, Duplication & Race Conditions

**Execution Mode:** **Subagent D (Parallel — Wave 3, depends on Task 3)**

**Files:**
- Modify: `Psyhology/src/components/HistoryView.vue`
- Modify: `Psyhology/src/components/AdminResultsView.vue`
- Modify: `Psyhology/src/components/AdminAllResultsView.vue`
- Modify: `Psyhology/src/components/__tests__/HistoryView-report.spec.js`
- Modify: `Psyhology/src/components/__tests__/AdminViews-report.spec.js`

**Interfaces:**
- Consumes: `downloadProtocolReportPdf` from `Psyhology/src/utils/download.js` (Task 3).
- Produces: clean report download flow with visible `detailError` banner inside detail card, `isDownloadingReport` button lock, and race-free request counters.

- [ ] **Step 1: Write/update failing tests**
  - Update `HistoryView-report.spec.js` and `AdminViews-report.spec.js` to open a protocol via UI interaction (not mutating `wrapper.vm.selectedProtocol`), mock `getProtocols` properly, remove unused `testid` param.
  - Assert that when `getProtocolReport` rejects with an `ApiError`, the error message is rendered inside the detail view (`selectedProtocol` active).
  - Assert double-clicking the report button triggers only one request while in flight.
- [ ] **Step 2: Run tests to verify they fail**
  - `npm --prefix Psyhology test -- src/components/__tests__/HistoryView-report.spec.js src/components/__tests__/AdminViews-report.spec.js`
- [ ] **Step 3: Implement fixes in all 3 views**
  - Replace duplicated `downloadReport()` bodies with `downloadProtocolReportPdf(...)` + `isDownloadingReport` guard.
  - Render `detailError` inside the `v-if="selectedProtocol"` detail card in all 3 views.
  - Add request counter in `HistoryView.loadProtocols` & `openProtocol` (invalidate on page change / back).
  - Separate `detailRequestId` from `summaryRequestId` in `AdminAllResultsView.vue`; validate `dateFrom > dateTo` **before** clearing `summary.value`.
  - Remove dead `defineExpose({ refresh: loadProtocols })` in `HistoryView.vue`.
- [ ] **Step 4: Run tests to verify they pass**
  - `npm --prefix Psyhology test -- src/components/__tests__/HistoryView*.spec.js src/components/__tests__/Admin*.spec.js`
- [ ] **Step 5: Commit**
  - `git add Psyhology/src/components/HistoryView.vue Psyhology/src/components/AdminResultsView.vue Psyhology/src/components/AdminAllResultsView.vue Psyhology/src/components/__tests__/HistoryView-report.spec.js Psyhology/src/components/__tests__/AdminViews-report.spec.js && git commit -m "fix(frontend): show report errors in detail views, deduplicate download, fix race conditions"`

---

### Task 6: Fix `TestRunner` Abort-Retry Lock & Clean Up Other Vue Components

**Execution Mode:** **Subagent E (Parallel — Wave 3, disjoint from Task 5)**

**Files:**
- Modify: `Psyhology/src/components/TestRunner.vue`
- Modify: `Psyhology/src/components/ResultView.vue`
- Modify: `Psyhology/src/components/AdminPatientsView.vue`
- Modify: `Psyhology/src/components/ProtocolPagination.vue`
- Modify: `Psyhology/src/components/__tests__/TestRunner.spec.js`

**Interfaces:**
- Consumes: none.
- Produces: recoverable abort retry in `TestRunner`, clean disposal guards, debounced search in `AdminPatientsView`, safe pagination watcher.

- [ ] **Step 1: Write failing tests in `TestRunner.spec.js`**
  - Simulate `abortSession` rejecting once then succeeding: assert `"Повторить прерывание"` button stays enabled after the failure and completes the abort on retry.
- [ ] **Step 2: Run tests to verify they fail**
  - `npm --prefix Psyhology test -- src/components/__tests__/TestRunner.spec.js`
- [ ] **Step 3: Implement fixes**
  - `TestRunner.vue`: allow `canAbort` when `pendingAbort.value && !isSubmitting.value`; add `if (disposed) return` in `catch`/`finally` blocks; clear wrong-flash timer cleanly inside `nextTick`.
  - `ResultView.vue`: remove redundant `watch(() => props.session.session_code, ...)` (already keyed in `App.vue`).
  - `AdminPatientsView.vue`: debounce `@input="loadPatients"` (e.g. 250ms, cleared on unmount); clear `actionError` when toggling/opening forms; use `!= null` instead of `!== null` for `patient.username`. Remove non-CSPRNG `Math.random()` fallback (throw clear message if `crypto.getRandomValues` is unavailable).
  - `ProtocolPagination.vue`: replace post-flush `watchEffect` with explicit `watch(() => [props.total, props.offset, props.limit], ...)` so transient transitions don't emit extra `'change'` events.
- [ ] **Step 4: Run tests to verify they pass**
  - `npm --prefix Psyhology test -- src/components/__tests__/TestRunner.spec.js src/components/__tests__/AdminViews.spec.js`
- [ ] **Step 5: Commit**
  - `git add Psyhology/src/components/TestRunner.vue Psyhology/src/components/ResultView.vue Psyhology/src/components/AdminPatientsView.vue Psyhology/src/components/ProtocolPagination.vue Psyhology/src/components/__tests__/TestRunner.spec.js && git commit -m "fix(frontend): unlock TestRunner abort retry and clean up Vue component bugs"`

---

### Task 7: Full Integration Verification & E2E Cleanup

**Execution Mode:** **Native (Sequential — Wave 4, depends on Tasks 2, 4, 5, 6)**

**Files:**
- Modify: `tests/e2e/test_mvp_uc01_uc04.py:21, 207`

- [ ] **Step 1: Clean up `tests/e2e/test_mvp_uc01_uc04.py`**
  - Remove unused helper `api_get` (line 21).
  - Fix redundant f-string `f'[data-testid^="patient-row-"]'` (line 207).
- [ ] **Step 2: Run full backend test suite**
  - `pytest backend/tests -v`
  - Expected: 100% PASS.
- [ ] **Step 3: Run full frontend test suite & production build**
  - `npm --prefix Psyhology test`
  - `npm --prefix Psyhology run build`
  - Expected: 100% PASS, clean Vite build.
- [ ] **Step 4: Commit E2E cleanup**
  - `git add tests/e2e/test_mvp_uc01_uc04.py && git commit -m "chore(e2e): remove unused helper and redundant f-string"`
