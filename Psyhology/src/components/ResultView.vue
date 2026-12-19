<script setup>
import { computed, ref, watch } from 'vue'
import { saveProtocol } from '@/api/client'
import ProtocolSummary from '@/components/ProtocolSummary.vue'
import { formatDateTime } from '@/utils/format'

const props = defineProps({
  session: {
    type: Object,
    required: true,
  },
})

const emit = defineEmits(['restart', 'open-history', 'session-saved'])

const isSaving = ref(false)
const saveError = ref('')
const saveMessage = ref('')
const savedProtocol = ref(null)
const isSaved = ref(Boolean(props.session?.is_saved))

watch(
  () => props.session.session_code,
  () => {
    isSaving.value = false
    saveError.value = ''
    saveMessage.value = ''
    savedProtocol.value = null
    isSaved.value = Boolean(props.session?.is_saved)
  },
)

const isCompleted = computed(() => props.session?.status === 'completed')
const statusLabel = computed(
  () => props.session?.status_label || (isCompleted.value ? 'Завершён' : 'Прерван'),
)
const testedAtFormatted = computed(() =>
  formatDateTime(props.session?.finished_at || props.session?.started_at),
)

async function handleSave() {
  if (!isCompleted.value || isSaving.value) return
  isSaving.value = true
  saveError.value = ''

  try {
    const response = await saveProtocol(props.session.session_code)
    isSaved.value = true
    savedProtocol.value = response?.protocol || null
    saveMessage.value = response?.message || 'Результат сохранён'
    emit('session-saved', props.session.session_code)
  } catch (err) {
    saveError.value = err?.message || 'Не удалось сохранить результат в историю.'
  } finally {
    isSaving.value = false
  }
}
</script>

<template>
  <section class="card result-card" data-testid="result-view">
    <!-- Header -->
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
          :disabled="isSaving"
          @click="emit('restart')"
        >
          Пройти новый тест
        </button>
      </div>
    </div>

    <!-- Save / Aborted notice block (UC-03) -->
    <div v-if="isCompleted" class="save-panel" data-testid="save-panel">
      <div v-if="isSaved" class="alert alert-success" role="status" data-testid="save-confirmation">
        <div class="save-confirmation-text">
          <strong>{{ saveMessage || 'Результат сохранён' }}</strong>
          <span v-if="savedProtocol?.protocol_code" class="mono protocol-chip">
            {{ savedProtocol.protocol_code }}
          </span>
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

      <div v-if="saveError" class="alert alert-error" role="alert" data-testid="save-error">
        <span>{{ saveError }}</span>
      </div>

      <div class="save-actions">
        <button
          type="button"
          class="btn"
          :class="isSaved ? 'btn-secondary' : 'btn-primary'"
          data-testid="save-protocol-btn"
          :disabled="isSaving"
          @click="handleSave"
        >
          {{ isSaving ? 'Сохранение…' : isSaved ? 'Сохранить повторно' : 'Сохранить' }}
        </button>
        <span class="save-hint">
          {{
            isSaved
              ? 'Протокол уже записан в историю тестирований.'
              : 'Сохранение добавляет завершённый протокол в историю тестирований.'
          }}
        </span>
      </div>
    </div>

    <div
      v-else
      class="alert alert-warning"
      role="status"
      data-testid="aborted-save-notice"
    >
      <span>
        Сохранение в историю недоступно: тест был прерван и полная серия из 5 таблиц не завершена.
      </span>
    </div>

    <!-- Measurements, chart, conditions, indices -->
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

.save-panel {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  background-color: var(--bg-page);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 1rem;
}

.save-confirmation-text {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.6rem;
}

.protocol-chip {
  font-size: 0.82rem;
  padding: 0.12rem 0.45rem;
  border-radius: 6px;
  background-color: rgba(22, 101, 52, 0.1);
}

.save-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.85rem;
}

.save-hint {
  font-size: 0.875rem;
  color: var(--text-secondary);
}
</style>
