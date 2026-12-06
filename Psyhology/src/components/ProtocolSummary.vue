<script setup>
import { computed } from 'vue'
import TimeBarChart from '@/components/TimeBarChart.vue'
import { formatConditionsList, formatSeconds } from '@/utils/format'

const props = defineProps({
  conditions: {
    type: Object,
    default: () => ({}),
  },
  measurements: {
    type: Array,
    default: () => [],
  },
  totalDurationMs: {
    type: Number,
    default: 0,
  },
  totalErrors: {
    type: Number,
    default: 0,
  },
  indices: {
    type: Object,
    default: () => ({
      available: false,
      er: null,
      vr: null,
      pu: null,
      reason: 'Индексы ЭР, ВР и ПУ доступны только после завершения всех 5 таблиц.',
    }),
  },
})

const conditionItems = computed(() => formatConditionsList(props.conditions))

const sortedMeasurements = computed(() =>
  [...props.measurements].sort((a, b) => a.table_number - b.table_number),
)

const indicesAvailable = computed(() => Boolean(props.indices?.available))

const indicesReason = computed(
  () =>
    props.indices?.reason ||
    'Индексы ЭР, ВР и ПУ доступны только после завершения всех 5 таблиц.',
)

function formatIndexValue(value, suffix = '') {
  if (!indicesAvailable.value || value === null || value === undefined || Number.isNaN(Number(value))) {
    return 'Недоступно'
  }
  return `${Number(value).toFixed(2)}${suffix}`
}
</script>

<template>
  <div class="summary-stack">
    <!-- Conditions summary -->
    <section class="summary-section" aria-labelledby="conditions-heading">
      <h3 id="conditions-heading" class="section-title">Условия прохождения</h3>
      <dl class="conditions-grid" data-testid="conditions-summary">
        <div v-for="item in conditionItems" :key="item.key" class="condition-item">
          <dt>{{ item.label }}</dt>
          <dd>{{ item.value }}</dd>
        </div>
      </dl>
    </section>

    <!-- Measurements table -->
    <section class="summary-section" aria-labelledby="measurements-heading">
      <div class="section-header-row">
        <h3 id="measurements-heading" class="section-title">Измерения по таблицам</h3>
        <span class="section-meta tabular-nums">
          Завершено таблиц: {{ sortedMeasurements.length }} из {{ conditions?.table_count ?? 5 }}
        </span>
      </div>

      <div v-if="sortedMeasurements.length === 0" class="empty-measurements">
        Ни одна таблица не была завершена до прерывания теста.
      </div>

      <div v-else class="table-scroll">
        <table class="measurements-table" data-testid="measurements-table">
          <thead>
            <tr>
              <th>Таблица</th>
              <th>Время прохождения</th>
              <th>Ошибки</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in sortedMeasurements" :key="row.table_number">
              <td class="tabular-nums">Таблица {{ row.table_number }} (T<sub>{{ row.table_number }}</sub>)</td>
              <td class="tabular-nums">{{ formatSeconds(row.duration_ms) }}</td>
              <td class="tabular-nums">{{ row.errors_count }}</td>
            </tr>
          </tbody>
          <tfoot>
            <tr>
              <td>Итого</td>
              <td class="tabular-nums" data-testid="total-duration">
                {{ formatSeconds(totalDurationMs) }}
              </td>
              <td class="tabular-nums" data-testid="total-errors">
                {{ totalErrors }}
              </td>
            </tr>
          </tfoot>
        </table>
      </div>
    </section>

    <!-- SVG Bar Chart -->
    <section class="summary-section" aria-labelledby="chart-heading">
      <h3 id="chart-heading" class="section-title">График времени по таблицам</h3>
      <TimeBarChart :measurements="sortedMeasurements" />
    </section>

    <!-- Indices block (ЭР, ВР, ПУ) -->
    <section class="summary-section indices-card" data-testid="indices-block" aria-labelledby="indices-heading">
      <div class="indices-header">
        <h3 id="indices-heading" class="section-title">Психофизиологические индексы (ЭР, ВР, ПУ)</h3>
        <span class="badge" :class="indicesAvailable ? 'badge-available' : 'badge-neutral'">
          {{ indicesAvailable ? 'Доступны' : 'Недоступны' }}
        </span>
      </div>

      <p v-if="!indicesAvailable" class="indices-reason" data-testid="indices-reason">
        {{ indicesReason }}
      </p>

      <div class="indices-grid">
        <div class="index-tile">
          <span class="index-code">ЭР</span>
          <span class="index-name">Эффективность работы</span>
          <span class="index-value tabular-nums" :class="{ 'is-available': indicesAvailable }">
            {{ formatIndexValue(indices?.er, ' с') }}
          </span>
          <span v-if="indicesAvailable" class="index-hint">Среднее время таблицы</span>
        </div>
        <div class="index-tile">
          <span class="index-code">ВР</span>
          <span class="index-name">Врабатываемость</span>
          <span class="index-value tabular-nums" :class="{ 'is-available': indicesAvailable }">
            {{ formatIndexValue(indices?.vr) }}
          </span>
          <span v-if="indicesAvailable" class="index-hint">Норма &lt; 1,00</span>
        </div>
        <div class="index-tile">
          <span class="index-code">ПУ</span>
          <span class="index-name">Психическая устойчивость</span>
          <span class="index-value tabular-nums" :class="{ 'is-available': indicesAvailable }">
            {{ formatIndexValue(indices?.pu) }}
          </span>
          <span v-if="indicesAvailable" class="index-hint">Норма &lt; 1,00</span>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.summary-stack {
  display: flex;
  flex-direction: column;
  gap: 1.5rem;
}

.summary-section {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.section-header-row {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 0.5rem;
}

.section-title {
  margin: 0;
  font-size: 1.05rem;
  font-weight: 700;
  color: var(--text-primary);
}

.section-meta {
  font-size: 0.875rem;
  color: var(--text-secondary);
}

.conditions-grid {
  margin: 0;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
  gap: 0.625rem;
}

.condition-item {
  background-color: var(--bg-page);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 0.625rem 0.75rem;
}

.condition-item dt {
  font-size: 0.78rem;
  color: var(--text-muted);
  margin-bottom: 0.15rem;
}

.condition-item dd {
  margin: 0;
  font-size: 0.92rem;
  font-weight: 600;
  color: var(--text-primary);
}

.empty-measurements {
  padding: 1rem;
  border-radius: var(--radius-sm);
  background-color: var(--bg-page);
  border: 1px solid var(--border-subtle);
  color: var(--text-secondary);
  font-size: 0.9375rem;
}

.table-scroll {
  overflow-x: auto;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
}

.measurements-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.9375rem;
  text-align: left;
}

.measurements-table th,
.measurements-table td {
  padding: 0.75rem 1rem;
  border-bottom: 1px solid var(--border-subtle);
}

.measurements-table thead th {
  background-color: var(--bg-subtle);
  color: var(--text-secondary);
  font-weight: 600;
  font-size: 0.85rem;
}

.measurements-table tbody tr:last-child td {
  border-bottom: 1px solid var(--border-strong);
}

.measurements-table tfoot td {
  background-color: var(--bg-page);
  font-weight: 700;
  border-bottom: none;
}

.indices-card {
  background-color: var(--bg-page);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 1rem 1.125rem;
}

.indices-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}

.indices-reason {
  margin: 0;
  font-size: 0.92rem;
  color: var(--text-secondary);
}

.indices-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: 0.625rem;
}

.index-tile {
  background-color: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 0.75rem;
  display: flex;
  flex-direction: column;
  gap: 0.2rem;
}

.index-code {
  font-weight: 700;
  font-size: 0.95rem;
  color: var(--text-primary);
}

.index-name {
  font-size: 0.8rem;
  color: var(--text-muted);
}

.index-value {
  margin-top: 0.2rem;
  font-size: 0.875rem;
  font-weight: 600;
  color: var(--text-secondary);
}

.index-value.is-available {
  font-size: 1.15rem;
  font-weight: 700;
  color: var(--text-primary);
}

.index-hint {
  font-size: 0.76rem;
  color: var(--text-muted);
}

.badge-available {
  background-color: rgba(22, 101, 52, 0.12);
  color: #166534;
}
</style>
