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
    if (typeof item?.table_number === 'number') {
      map.set(item.table_number, item)
    }
  }
  return map
}

function formatIndex(value, unit = '') {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '—'
  return unit ? `${value.toFixed(2)} ${unit}` : value.toFixed(2)
}

function formatSignedSeconds(deltaMs) {
  if (typeof deltaMs !== 'number' || !Number.isFinite(deltaMs)) return '—'
  const prefix = deltaMs > 0 ? '+' : deltaMs < 0 ? '-' : ''
  return `${prefix}${(Math.abs(deltaMs) / 1000).toFixed(2)} с`
}

function formatSignedInt(delta) {
  if (typeof delta !== 'number' || !Number.isFinite(delta)) return '—'
  const prefix = delta > 0 ? '+' : ''
  return `${prefix}${delta}`
}

function formatSignedIndex(delta, unit = '') {
  if (typeof delta !== 'number' || !Number.isFinite(delta)) return '—'
  const prefix = delta > 0 ? '+' : delta < 0 ? '-' : ''
  const num = `${prefix}${Math.abs(delta).toFixed(2)}`
  return unit ? `${num} ${unit}` : num
}

function lowerIsBetterClass(delta) {
  if (typeof delta !== 'number' || !Number.isFinite(delta) || delta === 0) return 'delta-neutral'
  return delta < 0 ? 'delta-better' : 'delta-worse'
}

const rows = computed(() => {
  const a = earlier.value
  const b = later.value
  const aTables = buildTableMap(a)
  const bTables = buildTableMap(b)

  const aTotal = typeof a?.total_duration_ms === 'number' ? a.total_duration_ms : null
  const bTotal = typeof b?.total_duration_ms === 'number' ? b.total_duration_ms : null
  const totalDelta = aTotal !== null && bTotal !== null ? bTotal - aTotal : null

  const aErrors = typeof a?.total_errors === 'number' ? a.total_errors : null
  const bErrors = typeof b?.total_errors === 'number' ? b.total_errors : null
  const errorsDelta = aErrors !== null && bErrors !== null ? bErrors - aErrors : null

  const aEr = a?.indices?.available ? a.indices.er : null
  const bEr = b?.indices?.available ? b.indices.er : null
  const erDelta =
    typeof aEr === 'number' && typeof bEr === 'number' ? Number((bEr - aEr).toFixed(2)) : null

  const aVr = a?.indices?.available ? a.indices.vr : null
  const bVr = b?.indices?.available ? b.indices.vr : null
  const vrDelta =
    typeof aVr === 'number' && typeof bVr === 'number' ? Number((bVr - aVr).toFixed(2)) : null

  const aPu = a?.indices?.available ? a.indices.pu : null
  const bPu = b?.indices?.available ? b.indices.pu : null
  const puDelta =
    typeof aPu === 'number' && typeof bPu === 'number' ? Number((bPu - aPu).toFixed(2)) : null

  const result = [
    {
      key: 'total-duration',
      testid: 'compare-row-total-duration',
      label: 'Общее время',
      valA: formatSeconds(aTotal),
      valB: formatSeconds(bTotal),
      delta: formatSignedSeconds(totalDelta),
      deltaClass: lowerIsBetterClass(totalDelta),
    },
    {
      key: 'total-errors',
      testid: 'compare-row-total-errors',
      label: 'Ошибки',
      valA: aErrors !== null ? String(aErrors) : '—',
      valB: bErrors !== null ? String(bErrors) : '—',
      delta: formatSignedInt(errorsDelta),
      deltaClass: lowerIsBetterClass(errorsDelta),
    },
    {
      key: 'er',
      testid: 'compare-row-er',
      label: 'ЭР (эффективность работы)',
      valA: formatIndex(aEr, 'с'),
      valB: formatIndex(bEr, 'с'),
      delta: formatSignedIndex(erDelta, 'с'),
      deltaClass: lowerIsBetterClass(erDelta),
    },
    {
      key: 'vr',
      testid: 'compare-row-vr',
      label: 'ВР (врабатываемость)',
      valA: formatIndex(aVr),
      valB: formatIndex(bVr),
      delta: formatSignedIndex(vrDelta),
      deltaClass: 'delta-neutral',
    },
    {
      key: 'pu',
      testid: 'compare-row-pu',
      label: 'ПУ (псих. устойчивость)',
      valA: formatIndex(aPu),
      valB: formatIndex(bPu),
      delta: formatSignedIndex(puDelta),
      deltaClass: 'delta-neutral',
    },
  ]

  for (let tableNum = 1; tableNum <= 5; tableNum += 1) {
    const mA = aTables.get(tableNum)
    const mB = bTables.get(tableNum)
    const dA = typeof mA?.duration_ms === 'number' ? mA.duration_ms : null
    const dB = typeof mB?.duration_ms === 'number' ? mB.duration_ms : null
    const dDelta = dA !== null && dB !== null ? dB - dA : null

    result.push({
      key: `table-${tableNum}`,
      testid: `compare-row-table-${tableNum}`,
      label: `Таблица ${tableNum}`,
      valA: formatSeconds(dA),
      valB: formatSeconds(dB),
      delta: formatSignedSeconds(dDelta),
      deltaClass: lowerIsBetterClass(dDelta),
    })
  }

  return result
})

const barRows = computed(() => {
  const aTables = buildTableMap(earlier.value)
  const bTables = buildTableMap(later.value)
  const durations = []
  for (let tableNum = 1; tableNum <= 5; tableNum += 1) {
    const dA = aTables.get(tableNum)?.duration_ms
    const dB = bTables.get(tableNum)?.duration_ms
    if (typeof dA === 'number' && Number.isFinite(dA)) durations.push(dA)
    if (typeof dB === 'number' && Number.isFinite(dB)) durations.push(dB)
  }
  const maxMs = Math.max(1, ...durations)

  return [1, 2, 3, 4, 5].map((tableNum) => {
    const dA = aTables.get(tableNum)?.duration_ms ?? null
    const dB = bTables.get(tableNum)?.duration_ms ?? null
    return {
      tableNumber: tableNum,
      labelA: formatSeconds(dA),
      labelB: formatSeconds(dB),
      pctA: typeof dA === 'number' ? Math.max(4, Math.round((dA / maxMs) * 100)) : 0,
      pctB: typeof dB === 'number' ? Math.max(4, Math.round((dB / maxMs) * 100)) : 0,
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

    <div class="compare-cards-meta">
      <div class="meta-box" data-testid="compare-header-a">
        <span class="meta-badge meta-badge-a">Протокол A (ранний)</span>
        <div class="meta-codes">
          <span class="mono code-chip">{{ earlier.session_code }}</span>
          <span class="mono code-chip">{{ earlier.protocol_code }}</span>
        </div>
        <div class="meta-date tabular-nums">{{ formatDateTime(earlier.tested_at || earlier.saved_at) }}</div>
      </div>

      <div class="meta-box" data-testid="compare-header-b">
        <span class="meta-badge meta-badge-b">Протокол B (поздний)</span>
        <div class="meta-codes">
          <span class="mono code-chip">{{ later.session_code }}</span>
          <span class="mono code-chip">{{ later.protocol_code }}</span>
        </div>
        <div class="meta-date tabular-nums">{{ formatDateTime(later.tested_at || later.saved_at) }}</div>
      </div>
    </div>

    <div class="compare-table-wrap">
      <table class="compare-table">
        <thead>
          <tr>
            <th>Показатель</th>
            <th>Протокол A</th>
            <th>Протокол B</th>
            <th>Разница (B − A)</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in rows" :key="row.key" :data-testid="row.testid">
            <td>{{ row.label }}</td>
            <td class="tabular-nums">{{ row.valA }}</td>
            <td class="tabular-nums">{{ row.valB }}</td>
            <td class="tabular-nums">
              <span class="delta-pill" :class="row.deltaClass">{{ row.delta }}</span>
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

.compare-cards-meta {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: 0.85rem;
}

.meta-box {
  padding: 0.85rem 1rem;
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  background-color: var(--bg-subtle, #f8fafc);
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
}

.meta-badge {
  font-size: 0.78rem;
  font-weight: 600;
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
  gap: 0.4rem;
}

.meta-date {
  font-size: 0.85rem;
  color: var(--text-muted);
}

.compare-table-wrap {
  overflow-x: auto;
}

.compare-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.92rem;
}

.compare-table th,
.compare-table td {
  padding: 0.6rem 0.75rem;
  border-bottom: 1px solid var(--border-subtle);
  text-align: left;
}

.compare-table th {
  font-weight: 600;
  color: var(--text-muted);
}

.delta-pill {
  display: inline-block;
  padding: 0.15rem 0.5rem;
  border-radius: 999px;
  font-weight: 600;
  font-size: 0.85rem;
}

.delta-better {
  background-color: #dcfce7;
  color: #166534;
}

.delta-worse {
  background-color: #fee2e2;
  color: #991b1b;
}

.delta-neutral {
  background-color: #f1f5f9;
  color: #475569;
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

.btn-sm {
  padding: 0.35rem 0.7rem;
  font-size: 0.84rem;
}

.code-chip {
  font-size: 0.8rem;
  padding: 0.15rem 0.5rem;
  border-radius: 6px;
  background-color: var(--bg-subtle);
  border: 1px solid var(--border-subtle);
  color: var(--text-muted);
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
</style>
