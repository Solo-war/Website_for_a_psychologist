# Patient Help Tab («Справка») Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:executing-plans` (Native — recommended here since it's 2 small sequential frontend tasks) or `superpowers:subagent-driven-development` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a dedicated **«Справка»** tab in the patient (`isPatient`) navigation explaining the Schulte Tables methodology, exact `ЭР`/`ВР`/`ПУ` formulas, a worked numerical example matching `docs/mvp-contract.md`, result interpretation, and rules for errors, aborting, saving, comparing, and PDF reports.

**Architecture:** Create a pure, self-contained presentation component `HelpView.vue` with a quick button to jump to testing (`@go-to-test`), and mount it inside `App.vue` as a third patient-only navigation tab (`activeTab === 'help'`) while preserving active `TestRunner`/`ResultView` state via `v-show`.

**Tech Stack:** Vue 3 (`<script setup>`), Vite, Vitest, Vue Test Utils (`Psyhology/`).

**Spec:** User request (2026-12-20, Variant 2 — dedicated «Справка» tab for patient `user`) + formulas from [`docs/mvp-contract.md`](../../mvp-contract.md).

---

## Global Constraints

- Add the **«Справка»** tab ONLY for `isPatient` (`App.vue` patient nav). Do not change admin navigation or backend APIs.
- Preserve active test session state when switching to **«Справка»** and back (existing `v-show="activeTab === 'test'"` behavior).
- Formulas and worked example values MUST match `docs/mvp-contract.md` verbatim (`T1=24.35`, `T2=22.10`, `T3=25.80`, `T4=23.40`, `T5=21.95`, total `117.60 с`, `ЭР = 23.52 с`, `ВР = 1.04`, `ПУ = 0.99`).
- All copy and labels in Russian, using existing CSS tokens (`--bg-surface`, `--bg-subtle`, `--border-subtle`, `--text-muted`, `--accent`, `.card`, `.btn`, `.btn-primary`, `.tabular-nums`).

## Review Focus

1. **Formula / rounding accuracy:** Verify `HelpView.vue` clearly states that `ВР` and `ПУ` divide by the unrounded `ЭР` (`ЭР_raw`), matching `backend/app/services.py:compute_indices` — pinned in Task 1 test.
2. **Active test preservation on tab switch:** Switching `Тестирование` → `Справка` → `Тестирование` must NOT unmount or reset `TestRunner` / `ResultView` — pinned in Task 2 test.
3. **Role isolation:** Admin (`isAdmin`) navigation must NOT show `[data-testid="nav-help"]` — pinned in Task 2 test.
4. **Reset on logout/login:** `activeTab` resets to `'test'` on logout/re-login (`clearSessionState` / `handleLoggedIn`) — verified in Task 2.
5. **Clear non-diagnostic disclaimer:** Patient sees a clear note that indices are informational and interpreted by a psychologist — pinned in Task 1 test.

---

### Task 1: Create `HelpView.vue` and Unit Spec

**Files:**
- Create: `Psyhology/src/components/HelpView.vue`
- Test: `Psyhology/src/components/__tests__/HelpView.spec.js`

**Interfaces:**
- Consumes: none (pure static presentation component with no API calls).
- Produces:
  - `HelpView.vue` emitting `['go-to-test']`.
  - Test IDs: `help-view`, `help-formulas`, `help-example`, `help-interpretation`, `help-disclaimer`, `help-go-to-test-btn`.

- [ ] **Step 1: Write failing test in `Psyhology/src/components/__tests__/HelpView.spec.js`**
  - Renders `[data-testid="help-view"]`.
  - Contains `ЭР`, `ВР`, `ПУ` formulas and states `ВР`/`ПУ` use unrounded `ЭР`.
  - Contains worked example values `24.35`, `22.10`, `25.80`, `23.40`, `21.95`, `117.60`, `23.52`, `1.04`, `0.99`.
  - Contains interpretation rules (`< 1,00` vs `≥ 1,00`) and non-diagnostic disclaimer in `[data-testid="help-disclaimer"]`.
  - Clicking `[data-testid="help-go-to-test-btn"]` emits `'go-to-test'`.
- [ ] **Step 2: Run test to verify it fails**
  - Run: `npm --prefix Psyhology test -- src/components/__tests__/HelpView.spec.js`
  - Expected: FAIL (`HelpView.vue` not found).
- [ ] **Step 3: Implement `Psyhology/src/components/HelpView.vue`**
  - Sections:
    1. **О методике «Таблицы Шульте»** (purpose, 5 tables `5 × 5`, numbers `1..25`).
    2. **Как проходит измерение и правила** (per-table timer in ms/s, errors don't stop timer, abort allowed only before first click in current table, saving to history is explicit).
    3. **Формулы расчёта показателей (`data-testid="help-formulas"`)** (`Общее время`, `Общее число ошибок`, `ЭР`, `ВР`, `ПУ`, noting unrounded `ЭР_raw` and when indices are unavailable).
    4. **Пример расчёта (`data-testid="help-example"`)** (exact numbers from `docs/mvp-contract.md`).
    5. **Как читать значения (`data-testid="help-interpretation"`)** (`ЭР`, `ВР < 1,00` vs `≥ 1,00`, `ПУ < 1,00` vs `≥ 1,00`, comparison `Δ = B − A` in UC-07).
    6. **Отказ от медицинской интерпретации (`data-testid="help-disclaimer"`)** + button **«Перейти к тестированию»** (`@click="emit('go-to-test')"`).
- [ ] **Step 4: Run test to verify it passes**
  - Run: `npm --prefix Psyhology test -- src/components/__tests__/HelpView.spec.js`
  - Expected: PASS.

---

### Task 2: Wire «Справка» Tab into `App.vue` and Verify

**Files:**
- Modify: `Psyhology/src/App.vue:18, 100-108, 139-158, 243-249`
- Test: `Psyhology/src/components/__tests__/HelpView.spec.js` (or `AppTabPreservation.spec.js` — add focused tests in `AppHelpTab.spec.js`)
- Create: `Psyhology/src/components/__tests__/AppHelpTab.spec.js`

**Interfaces:**
- Consumes: `HelpView` from `@/components/HelpView.vue`.
- Produces: Patient nav button `[data-testid="nav-help"]` with `openHelpTab()`.

- [ ] **Step 1: Write failing test in `Psyhology/src/components/__tests__/AppHelpTab.spec.js`**
  - When logged in as `patient`: `[data-testid="nav-help"]` exists; clicking it displays `[data-testid="help-view"]`; clicking `[data-testid="help-go-to-test-btn"]` returns to `TestRunner`.
  - When logged in as `patient` with an active test session: switching `Тестирование` → `Справка` → `Тестирование` keeps the same `TestRunner` instance (no extra `createSession` call).
  - When logged in as `admin`: `[data-testid="nav-help"]` does NOT exist.
- [ ] **Step 2: Run test to verify it fails**
  - Run: `npm --prefix Psyhology test -- src/components/__tests__/AppHelpTab.spec.js`
  - Expected: FAIL (`nav-help` not found).
- [ ] **Step 3: Update `Psyhology/src/App.vue`**
  - Import `HelpView`.
  - Update `activeTab` comment to `'test' | 'history' | 'help'`.
  - Add `openHelpTab()` setting `activeTab.value = 'help'`.
  - Add `<button ... data-testid="nav-help" @click="openHelpTab">Справка</button>` inside `v-if="isPatient"` nav.
  - Render `<HelpView v-if="activeTab === 'help'" @go-to-test="openTestTab" />` right after `<HistoryView ... />`.
- [ ] **Step 4: Run full frontend test suite & production build**
  - Run: `npm --prefix Psyhology test`
  - Run: `npm --prefix Psyhology run build`
  - Expected: 100% PASS and clean Vite build.
