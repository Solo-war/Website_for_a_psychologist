# Protocol Compare Table Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:executing-plans` (Native — recommended here since it's 2 small sequential frontend edits) to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Redesign `ProtocolCompare.vue` into a single aligned 3-column bordered table (`Показатель` | `Протокол A (ранний)` | `Протокол B (поздний)`), remove the `Разница (B − A)` column, and highlight the better numeric value directly in the A or B cell.

**Architecture:** Move protocol A/B metadata headers into the table's `<thead>` so they align directly above their numeric value columns (`table-layout: fixed`, `40% / 30% / 30%`), add `isBetterA` / `isBetterB` flags to comparable rows (lower is better for `Общее время`, `Ошибки`, `ЭР`, and `Таблица 1..5`; ties and `ВР`/`ПУ` stay neutral), and keep the paired bar chart below. Update the corresponding row in `HelpView.vue` so the help text matches the new UI.

**Tech Stack:** Vue 3 (`<script setup>`), Vite, Vitest, Vue Test Utils (`Psyhology/`).

**Spec:** User feedback + screenshot (2026-12-20).

---

## Global Constraints

- Keep existing `data-testid` attributes (`protocol-compare`, `compare-back-btn`, `compare-header-a`, `compare-header-b`, `compare-row-total-duration`, `compare-row-total-errors`, `compare-row-er`, `compare-row-vr`, `compare-row-pu`, `compare-row-table-1`..`5`).
- Do not change backend APIs or `HistoryView.vue`.
- Keep the paired bar chart (`Время по таблицам (A vs B)`) below the table.
- Use `Number.isFinite` guards so unavailable/missing values render `'—'` without highlighting or `NaN`.

## Review Focus

1. **Equal values (tie) between A and B:** Neither cell receives `.cell-better` — pinned in Task 1 test.
2. **Unavailable `indices` or missing table:** Missing cell renders `'—'`, and neither cell receives `.cell-better` — pinned in Task 1 test.
3. **`ВР` and `ПУ` rows:** Neither cell receives `.cell-better` (neutral display) — pinned in Task 1 test.
4. **No leftover delta column:** `Разница (B − A)` header and `.delta-pill` elements are removed — pinned in Task 1 test.
5. **Consistency with `HelpView.vue`:** The comparison row in `HelpView.vue` no longer references `Δ = B − A` — updated in Task 2.

---

### Task 1: Convert `ProtocolCompare.vue` to Aligned 3-Column Table with Best-Value Highlighting

**Files:**
- Modify: `Psyhology/src/components/ProtocolCompare.vue`
- Modify: `Psyhology/src/components/__tests__/ProtocolCompare.spec.js`

**Interfaces:**
- Consumes: props `{ protocolA, protocolB }`, emit `['back']`.
- Produces: 3-column bordered table with `<thead>` containing `[data-testid="compare-header-a"]` and `[data-testid="compare-header-b"]`, `<tbody>` cells `[data-testid="compare-cell-a-<key>"]` and `[data-testid="compare-cell-b-<key>"]` with `.cell-better` class on the lower numeric value for lower-is-better rows.

- [ ] **Step 1: Update `Psyhology/src/components/__tests__/ProtocolCompare.spec.js` (RED)**
  - Assert `Разница` is NOT present in the rendered text.
  - Assert `[data-testid="compare-header-a"]` contains `SCH-early` and `[data-testid="compare-header-b"]` contains `SCH-late` inside `<thead>`.
  - Assert `compare-cell-b-total-duration` has `.cell-better` (`105.20 с < 117.60 с`) while `compare-cell-a-total-duration` does not.
  - Assert `compare-cell-b-total-errors` has `.cell-better` (`2 < 4`).
  - Assert `compare-cell-b-er` has `.cell-better` (`21.04 с < 23.52 с`).
  - Assert neither cell in `compare-row-vr` nor `compare-row-pu` has `.cell-better`.
  - Assert neither cell has `.cell-better` on a tie or when one value is unavailable (`'—'`).
- [ ] **Step 2: Run spec to verify it fails**
  - Run: `npm --prefix Psyhology test -- src/components/__tests__/ProtocolCompare.spec.js`
  - Expected: FAIL.
- [ ] **Step 3: Refactor `Psyhology/src/components/ProtocolCompare.vue`**
  - Remove `.compare-cards-meta` div and move protocol A/B header info into `<thead>` (`<th>` with `data-testid="compare-header-a"` and `data-testid="compare-header-b"`).
  - Remove the `Разница (B − A)` column and unused delta helpers (`formatSignedSeconds`, `formatSignedInt`, `formatSignedIndex`, `.delta-pill`, `.delta-*`).
  - Compute `betterSide` (`'a' | 'b' | null`) with `Number.isFinite` checks for `total-duration`, `total-errors`, `er`, and `table-1`..`table-5` (always `null` for `vr`, `pu`, ties, or missing values).
  - Style `.compare-table` with `table-layout: fixed`, column widths `40% / 30% / 30%`, crisp `1px solid var(--border-subtle)` borders, right-aligned numeric cells (`.num-cell`), and subtle green `.cell-better` highlight (`background-color: #dcfce7; color: #166534; font-weight: 700;`).
- [ ] **Step 4: Run spec to verify it passes**
  - Run: `npm --prefix Psyhology test -- src/components/__tests__/ProtocolCompare.spec.js`
  - Expected: PASS.

---

### Task 2: Align `HelpView.vue` Wording & Run Full Verification

**Files:**
- Modify: `Psyhology/src/components/HelpView.vue:159-166`

- [ ] **Step 1: Update the comparison row in `HelpView.vue`**
  - Replace `Сравнение (Δ = B − A)` / `Отрицательная Δ для времени и ошибок` with `Сравнение протоколов` / `Подсветка лучшего значения` describing the side-by-side table (lower time, errors, and `ЭР` are highlighted).
- [ ] **Step 2: Run full frontend test suite & production build**
  - Run: `npm --prefix Psyhology test`
  - Run: `npm --prefix Psyhology run build`
  - Expected: 15/15 test files pass and clean Vite build.
