<script setup>
import { computed } from 'vue'
import ProtocolSummary from '@/components/ProtocolSummary.vue'
import { formatDateTime } from '@/utils/format'

const props = defineProps({
  session: {
    type: Object,
    required: true,
  },
})

const emit = defineEmits(['restart', 'open-history'])

const isCompleted = computed(() => props.session?.status === 'completed')
const statusLabel = computed(
  () => props.session?.status_label || (isCompleted.value ? 'Завершён' : 'Прерван'),
)
const testedAtFormatted = computed(() =>
  formatDateTime(props.session?.finished_at || props.session?.started_at),
)
</script>

<template>
  <section class="card result-card" data-testid="result-view">
    <!-- Заголовок -->
    <div class="result-header">
      <div class="result-title-group">
        <div class="status-row">
          <span
            class="badge"
            :class="isCompleted ? 'badge-completed' : 'badge-aborted'"
            data-testid="result-status"
          >
            {{ statusLabel }}
          </span>
          <span class="session-code mono" data-testid="result-session-code">
            {{ session.session_code }}
          </span>
        </div>
        <h2 class="result-heading">Результаты тестирования</h2>
        <p class="result-meta">
          Испытуемый: <strong>{{ session.subject?.display_name || 'Пациент' }}</strong>
          · Дата: <span class="tabular-nums">{{ testedAtFormatted }}</span>
        </p>
      </div>

      <div class="result-header-actions">
        <button
          type="button"
          class="btn btn-secondary"
          data-testid="new-test-btn"
          @click="emit('restart')"
        >
          Пройти новый тест
        </button>
      </div>
    </div>

    <!-- Уведомление об автоматическом сохранении в историю -->
    <div
      class="alert auto-saved-notice"
      :class="isCompleted ? 'alert-success' : 'alert-warning'"
      role="status"
      data-testid="auto-saved-notice"
    >
      <div class="auto-saved-text">
        <strong>
          {{
            isCompleted
              ? 'Результат автоматически сохранён в историю.'
              : 'Попытка прервана и автоматически сохранена в историю.'
          }}
        </strong>
      </div>
      <button
        type="button"
        class="btn btn-primary"
        data-testid="open-history-btn"
        @click="emit('open-history')"
      >
        Открыть историю
      </button>
    </div>

    <!-- Измерения, график, условия и индексы -->
    <ProtocolSummary
      :conditions="session.conditions"
      :measurements="session.measurements"
      :total-duration-ms="session.total_duration_ms"
      :total-errors="session.total_errors"
      :indices="session.indices"
    />
  </section>
</template>

<style scoped>
.result-card {
  display: flex;
  flex-direction: column;
  gap: 1.5rem;
}

.result-header {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 1rem;
  padding-bottom: 1rem;
  border-bottom: 1px solid var(--border-subtle);
}

.result-title-group {
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
}

.status-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.6rem;
}

.session-code {
  font-size: 0.85rem;
  color: var(--text-muted);
  background-color: var(--bg-page);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 0.18rem 0.5rem;
}

.result-heading {
  margin: 0;
  font-size: 1.4rem;
  font-weight: 700;
}

.result-meta {
  margin: 0;
  font-size: 0.9375rem;
  color: var(--text-secondary);
}

.auto-saved-notice {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
}

.auto-saved-text {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.6rem;
}
</style>
