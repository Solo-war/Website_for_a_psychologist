<script setup>
import { computed } from 'vue'
import { formatSeconds } from '@/utils/format'

const props = defineProps({
  measurements: {
    type: Array,
    default: () => [],
  },
})

const CHART_WIDTH = 620
const CHART_HEIGHT = 250
const PADDING = { top: 28, right: 20, bottom: 44, left: 52 }

const plotWidth = CHART_WIDTH - PADDING.left - PADDING.right
const plotHeight = CHART_HEIGHT - PADDING.top - PADDING.bottom

const sortedMeasurements = computed(() =>
  [...props.measurements].sort((a, b) => a.table_number - b.table_number),
)

const maxDurationMs = computed(() => {
  const peak = sortedMeasurements.value.reduce(
    (max, item) => Math.max(max, Number(item.duration_ms) || 0),
    0,
  )
  // Обеспечиваем аккуратную ненулевую шкалу даже для очень быстрых тестов.
  const padded = Math.max(peak * 1.18, 1000)
  const seconds = padded / 1000
  const niceStep = seconds <= 10 ? 2 : seconds <= 30 ? 5 : seconds <= 60 ? 10 : 20
  return Math.ceil(seconds / niceStep) * niceStep * 1000
})

const yTicks = computed(() => {
  const steps = 4
  return Array.from({ length: steps + 1 }, (_, index) => {
    const ratio = index / steps
    const valueMs = maxDurationMs.value * ratio
    const y = PADDING.top + plotHeight - ratio * plotHeight
    return {
      y,
      label: `${valueMs / 1000} с`,
    }
  })
})

const bars = computed(() => {
  const items = sortedMeasurements.value
  const count = items.length
  if (count === 0) {
    return []
  }

  const slotWidth = plotWidth / Math.max(count, 5)
  const totalBarsWidth = slotWidth * count
  const offsetX = PADDING.left + (plotWidth - totalBarsWidth) / 2
  const barWidth = Math.min(54, slotWidth * 0.56)

  return items.map((item, idx) => {
    const durationMs = Math.max(0, Number(item.duration_ms) || 0)
    const barHeight = durationMs > 0 ? Math.max((durationMs / maxDurationMs.value) * plotHeight, 2) : 0
    const x = offsetX + idx * slotWidth + (slotWidth - barWidth) / 2
    const y = PADDING.top + plotHeight - barHeight

    return {
      tableNumber: item.table_number,
      durationMs,
      errorsCount: item.errors_count ?? 0,
      x,
      y,
      width: barWidth,
      height: barHeight,
      labelX: x + barWidth / 2,
      valueText: formatSeconds(durationMs),
    }
  })
})
</script>

<template>
  <div class="chart-wrapper" data-testid="time-bar-chart">
    <div v-if="sortedMeasurements.length === 0" class="chart-empty">
      Нет завершённых таблиц для построения графика.
    </div>

    <svg
      v-else
      :viewBox="`0 0 ${CHART_WIDTH} ${CHART_HEIGHT}`"
      class="chart-svg"
      role="img"
      aria-label="График времени прохождения таблиц Шульте"
    >
      <!-- Горизонтальные линии сетки и подписи оси Y -->
      <g v-for="(tick, idx) in yTicks" :key="idx">
        <line
          :x1="PADDING.left"
          :y1="tick.y"
          :x2="CHART_WIDTH - PADDING.right"
          :y2="tick.y"
          :class="idx === 0 ? 'axis-line' : 'grid-line'"
        />
        <text
          :x="PADDING.left - 8"
          :y="tick.y + 4"
          text-anchor="end"
          class="axis-label tabular-nums"
        >
          {{ tick.label }}
        </text>
      </g>

      <!-- Столбцы -->
      <g v-for="bar in bars" :key="bar.tableNumber">
        <rect
          :x="bar.x"
          :y="bar.y"
          :width="bar.width"
          :height="bar.height"
          rx="6"
          class="chart-bar"
        >
          <title>
            Таблица {{ bar.tableNumber }}: {{ bar.valueText }}, ошибок: {{ bar.errorsCount }}
          </title>
        </rect>

        <text
          :x="bar.labelX"
          :y="Math.max(14, bar.y - 7)"
          text-anchor="middle"
          class="bar-value tabular-nums"
        >
          {{ bar.valueText }}
        </text>

        <text
          :x="bar.labelX"
          :y="PADDING.top + plotHeight + 20"
          text-anchor="middle"
          class="x-label"
        >
          Т{{ bar.tableNumber }}
        </text>

        <text
          v-if="bar.errorsCount > 0"
          :x="bar.labelX"
          :y="PADDING.top + plotHeight + 35"
          text-anchor="middle"
          class="x-errors tabular-nums"
        >
          ош.: {{ bar.errorsCount }}
        </text>
      </g>
    </svg>
  </div>
</template>

<style scoped>
.chart-wrapper {
  width: 100%;
  background-color: var(--bg-page);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 0.75rem;
}

.chart-empty {
  padding: 2rem 1rem;
  text-align: center;
  color: var(--text-muted);
  font-size: 0.9375rem;
}

.chart-svg {
  display: block;
  width: 100%;
  height: auto;
  max-height: 270px;
}

.grid-line {
  stroke: #dce5ea;
  stroke-width: 1;
  stroke-dasharray: 4 4;
}

.axis-line {
  stroke: #9eb0bc;
  stroke-width: 1.25;
}

.axis-label {
  fill: #5a6e7c;
  font-size: 11px;
}

.chart-bar {
  fill: #186a62;
  transition: fill 0.15s ease;
}

.chart-bar:hover {
  fill: #13564f;
}

.bar-value {
  fill: #17252f;
  font-size: 11.5px;
  font-weight: 600;
}

.x-label {
  fill: #17252f;
  font-size: 12.5px;
  font-weight: 600;
}

.x-errors {
  fill: #b42318;
  font-size: 10.5px;
  font-weight: 600;
}
</style>
