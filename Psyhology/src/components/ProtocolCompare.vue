<script setup>
import { computed } from 'vue'
import { formatDateTime, formatSeconds } from '@/utils/format'

const props = defineProps({
  protocolA: {
    type: Object,
    required: true,
  },
  protocolB: {
    type: Object,
    required: true,
  },
})

const emit = defineEmits(['back'])

function toTimestamp(value) {
  if (!value) return 0
  const parsed = Date.parse(value)
  return Number.isFinite(parsed) ? parsed : 0
}

const orderedPair = computed(() => {
  const pair = [props.protocolA, props.protocolB]
  pair.sort((left, right) => {
    const testedDiff = toTimestamp(left?.tested_at) - toTimestamp(right?.tested_at)
    if (testedDiff !== 0) return testedDiff
    const savedDiff = toTimestamp(left?.saved_at) - toTimestamp(right?.saved_at)
    if (savedDiff !== 0) return savedDiff
    return String(left?.session_code || '').localeCompare(String(right?.session_code || ''))
  })
  return pair
})

const earlier = computed(() => orderedPair.value[0])
const later = computed(() => orderedPair.value[1])

function buildTableMap(protocol) {
  const map = new Map()
  for (const item of protocol?.measurements || []) {
    if (Number.isFinite(item?.table_number)) {
      map.set(item.table_number, item)
    }
  }
  return map
}

function asFiniteNumber(value) {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

function formatIndex(value, unit = '') {
  const num = asFiniteNumber(value)
  if (num === null) return '—'
  return unit ? `${num.toFixed(2)} ${unit}` : num.toFixed(2)
}

function getBetterSideLower(valA, valB) {
  const a = asFiniteNumber(valA)
  const b = asFiniteNumber(valB)
  if (a === null || b === null || a === b) return null
  return a < b ? 'a' : 'b'
}

const rows = computed(() => {
  const a = earlier.value
  const b = later.value
  const aTables = buildTableMap(a)
  const bTables = buildTableMap(b)

  const aTotal = asFiniteNumber(a?.total_duration_ms)
  const bTotal = asFiniteNumber(b?.total_duration_ms)

  const aErrors = asFiniteNumber(a?.total_errors)
  const bErrors = asFiniteNumber(b?.total_errors)

  const aEr = a?.indices?.available ? asFiniteNumber(a.indices.er) : null
  const bEr = b?.indices?.available ? asFiniteNumber(b.indices.er) : null

  const aVr = a?.indices?.available ? asFiniteNumber(a.indices.vr) : null
  const bVr = b?.indices?.available ? asFiniteNumber(b.indices.vr) : null

  const aPu = a?.indices?.available ? asFiniteNumber(a.indices.pu) : null
  const bPu = b?.indices?.available ? asFiniteNumber(b.indices.pu) : null

  const result = [
    {
      key: 'total-duration',
      testid: 'compare-row-total-duration',
      label: 'Общее время',
      valA: formatSeconds(aTotal),
      valB: formatSeconds(bTotal),
      betterSide: getBetterSideLower(aTotal, bTotal),
    },
    {
      key: 'total-errors',
      testid: 'compare-row-total-errors',
      label: 'Ошибки',
      valA: aErrors !== null ? String(aErrors) : '—',
      valB: bErrors !== null ? String(bErrors) : '—',
      betterSide: getBetterSideLower(aErrors, bErrors),
    },
    {
      key: 'er',
      testid: 'compare-row-er',
      label: 'ЭР (эффективность работы)',
      valA: formatIndex(aEr, 'с'),
      valB: formatIndex(bEr, 'с'),
      betterSide: getBetterSideLower(aEr, bEr),
    },
    {
      key: 'vr',
      testid: 'compare-row-vr',
      label: 'ВР (врабатываемость)',
      valA: formatIndex(aVr),
      valB: formatIndex(bVr),
      betterSide: getBetterSideLower(aVr, bVr),
    },
    {
      key: 'pu',
      testid: 'compare-row-pu',
      label: 'ПУ (псих. устойчивость)',
      valA: formatIndex(aPu),
      valB: formatIndex(bPu),
      betterSide: getBetterSideLower(aPu, bPu),
    },
  ]

  for (let tableNum = 1; tableNum <= 5; tableNum += 1) {
    const dA = asFiniteNumber(aTables.get(tableNum)?.duration_ms)
    const dB = asFiniteNumber(bTables.get(tableNum)?.duration_ms)

    result.push({
      key: `table-${tableNum}`,
      testid: `compare-row-table-${tableNum}`,
      label: `Таблица ${tableNum}`,
      valA: formatSeconds(dA),
      valB: formatSeconds(dB),
      betterSide: getBetterSideLower(dA, dB),
    })
  }

  return result
})

const barRows = computed(() => {
  const aTables = buildTableMap(earlier.value)
  const bTables = buildTableMap(later.value)
  const durations = []
  for (let tableNum = 1; tableNum <= 5; tableNum += 1) {
    const dA = asFiniteNumber(aTables.get(tableNum)?.duration_ms)
    const dB = asFiniteNumber(bTables.get(tableNum)?.duration_ms)
    if (dA !== null) durations.push(dA)
    if (dB !== null) durations.push(dB)
  }
  const maxMs = Math.max(1, ...durations)

  return [1, 2, 3, 4, 5].map((tableNum) => {
    const dA = asFiniteNumber(aTables.get(tableNum)?.duration_ms)
    const dB = asFiniteNumber(bTables.get(tableNum)?.duration_ms)
    return {
      tableNumber: tableNum,
      labelA: formatSeconds(dA),
      labelB: formatSeconds(dB),
      pctA: dA !== null ? Math.max(4, Math.round((dA / maxMs) * 100)) : 0,
      pctB: dB !== null ? Math.max(4, Math.round((dB / maxMs) * 100)) : 0,
    }
  })
})
</script>

<template>
  <section class="card compare-card" data-testid="protocol-compare">
    <div class="compare-header">
      <div>
        <button
          type="button"
          class="btn btn-secondary btn-sm"
          data-testid="compare-back-btn"
          @click="emit('back')"
        >
          ← Назад к списку
        </button>
        <h2 class="compare-heading">Сравнение протоколов</h2>
      </div>
    </div>

    <div class="compare-table-wrap">
      <table class="compare-table">
        <colgroup>
          <col class="col-label" />
          <col class="col-value" />
          <col class="col-value" />
        </colgroup>
        <thead>
          <tr>
            <th scope="col" class="th-label">Показатель</th>
            <th scope="col" class="th-protocol" data-testid="compare-header-a">
              <div class="meta-badge meta-badge-a">Протокол A (ранний)</div>
              <div class="meta-codes">
                <span class="mono code-chip">{{ earlier.session_code }}</span>
                <span class="mono code-chip">{{ earlier.protocol_code }}</span>
              </div>
              <div class="meta-date tabular-nums">
                {{ formatDateTime(earlier.tested_at || earlier.saved_at) }}
              </div>
            </th>
            <th scope="col" class="th-protocol" data-testid="compare-header-b">
              <div class="meta-badge meta-badge-b">Протокол B (поздний)</div>
              <div class="meta-codes">
                <span class="mono code-chip">{{ later.session_code }}</span>
                <span class="mono code-chip">{{ later.protocol_code }}</span>
              </div>
              <div class="meta-date tabular-nums">
                {{ formatDateTime(later.tested_at || later.saved_at) }}
              </div>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in rows" :key="row.key" :data-testid="row.testid">
            <td class="label-cell">{{ row.label }}</td>
            <td
              class="num-cell tabular-nums"
              :class="{ 'cell-better': row.betterSide === 'a' }"
              :data-testid="`compare-cell-a-${row.key}`"
            >
              {{ row.valA }}
            </td>
            <td
              class="num-cell tabular-nums"
              :class="{ 'cell-better': row.betterSide === 'b' }"
              :data-testid="`compare-cell-b-${row.key}`"
            >
              {{ row.valB }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="compare-bars">
      <h3 class="bars-heading">Время по таблицам (A vs B)</h3>
      <div class="bars-legend">
        <span><i class="legend-dot legend-a"></i> Протокол A</span>
        <span><i class="legend-dot legend-b"></i> Протокол B</span>
      </div>
      <div v-for="bar in barRows" :key="bar.tableNumber" class="bar-group">
        <div class="bar-label">Таблица {{ bar.tableNumber }}</div>
        <div class="bar-tracks">
          <div class="bar-row">
            <div class="bar-track">
              <div class="bar-fill bar-fill-a" :style="{ width: `${bar.pctA}%` }"></div>
            </div>
            <span class="bar-value tabular-nums">{{ bar.labelA }}</span>
          </div>
          <div class="bar-row">
            <div class="bar-track">
              <div class="bar-fill bar-fill-b" :style="{ width: `${bar.pctB}%` }"></div>
            </div>
            <span class="bar-value tabular-nums">{{ bar.labelB }}</span>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.compare-card {
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
}

.compare-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  padding-bottom: 1rem;
  border-bottom: 1px solid var(--border-subtle);
}

.compare-heading {
  margin: 0.6rem 0 0;
  font-size: 1.25rem;
}

.compare-table-wrap {
  overflow-x: auto;
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
}

.compare-table {
  width: 100%;
  min-width: 560px;
  border-collapse: collapse;
  table-layout: fixed;
  font-size: 0.94rem;
}

.col-label {
  width: 40%;
}

.col-value {
  width: 30%;
}

.compare-table th,
.compare-table td {
  padding: 0.7rem 0.9rem;
  border: 1px solid var(--border-subtle);
}

.compare-table thead th {
  background-color: var(--bg-subtle);
  vertical-align: top;
}

.compare-table thead tr th {
  border-top: none;
}

.compare-table tbody tr:last-child td {
  border-bottom: none;
}

.compare-table tr th:first-child,
.compare-table tr td:first-child {
  border-left: none;
}

.compare-table tr th:last-child,
.compare-table tr td:last-child {
  border-right: none;
}

.th-label {
  text-align: left;
  vertical-align: middle;
  font-weight: 700;
  color: var(--text-muted);
}

.th-protocol {
  text-align: right;
  font-weight: 400;
}

.meta-badge {
  font-size: 0.82rem;
  font-weight: 700;
  margin-bottom: 0.35rem;
}

.meta-badge-a {
  color: #1d4ed8;
}

.meta-badge-b {
  color: #047857;
}

.meta-codes {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 0.35rem;
  margin-bottom: 0.3rem;
}

.meta-date {
  font-size: 0.8rem;
  color: var(--text-muted);
}

.label-cell {
  text-align: left;
  font-weight: 500;
}

.num-cell {
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.cell-better {
  background-color: #dcfce7;
  color: #166534;
  font-weight: 700;
}

.compare-bars {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.bars-heading {
  margin: 0;
  font-size: 1rem;
}

.bars-legend {
  display: flex;
  gap: 1rem;
  font-size: 0.85rem;
  color: var(--text-muted);
}

.legend-dot {
  display: inline-block;
  width: 10px;
  height: 10px;
  border-radius: 2px;
  margin-right: 0.35rem;
}

.legend-a,
.bar-fill-a {
  background-color: #3b82f6;
}

.legend-b,
.bar-fill-b {
  background-color: #10b981;
}

.bar-group {
  display: grid;
  grid-template-columns: 95px 1fr;
  align-items: center;
  gap: 0.75rem;
}

.bar-label {
  font-size: 0.88rem;
  color: var(--text-muted);
}

.bar-tracks {
  display: flex;
  flex-direction: column;
  gap: 0.3rem;
}

.bar-row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.bar-track {
  flex: 1;
  min-width: 0;
}

.bar-fill {
  height: 10px;
  border-radius: 4px;
  transition: width 0.2s ease;
}

.bar-value {
  font-size: 0.82rem;
  color: var(--text-muted);
  white-space: nowrap;
  flex-shrink: 0;
}

.btn-sm {
  padding: 0.35rem 0.7rem;
  font-size: 0.84rem;
}

.code-chip {
  font-size: 0.76rem;
  padding: 0.12rem 0.45rem;
  border-radius: 6px;
  background-color: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  color: var(--text-muted);
}
</style>
