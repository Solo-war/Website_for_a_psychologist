<script setup>
import { onMounted, ref } from 'vue'
import { getProtocol, getProtocols } from '@/api/client'
import ProtocolCompare from '@/components/ProtocolCompare.vue'
import ProtocolPagination from '@/components/ProtocolPagination.vue'
import ProtocolSummary from '@/components/ProtocolSummary.vue'
import { downloadProtocolReportPdf } from '@/utils/download'
import { formatDateTime, formatSeconds } from '@/utils/format'

const props = defineProps({
  subject: {
    type: Object,
    default: null,
  },
})

const emit = defineEmits(['go-to-test'])

const isLoadingList = ref(false)
const listError = ref('')
const items = ref([])
const historySubject = ref(null)
const PAGE_LIMIT = 50
const offset = ref(0)
const total = ref(0)
let protocolsRequestId = 0
let detailRequestId = 0
let compareRequestId = 0

const selectedProtocol = ref(null)
const isLoadingDetail = ref(false)
const detailError = ref('')
const loadingSessionCode = ref('')
const isDownloadingReport = ref(false)

const isCompareMode = ref(false)
const selectedCompareCodes = ref([])
const comparedProtocols = ref(null)
const isLoadingCompare = ref(false)

async function loadProtocols(pageOffset = offset.value) {
  const requestId = ++protocolsRequestId
  detailRequestId += 1
  compareRequestId += 1
  isLoadingDetail.value = false
  loadingSessionCode.value = ''
  isDownloadingReport.value = false
  isLoadingCompare.value = false
  comparedProtocols.value = null
  isCompareMode.value = false
  selectedCompareCodes.value = []
  detailError.value = ''
  offset.value = pageOffset
  isLoadingList.value = true
  listError.value = ''

  try {
    const data = await getProtocols({ limit: PAGE_LIMIT, offset: offset.value })
    if (requestId !== protocolsRequestId) return
    items.value = Array.isArray(data?.items) ? data.items : []
    total.value = data.total
    historySubject.value = data?.subject || props.subject
  } catch (err) {
    if (requestId === protocolsRequestId) {
      listError.value = err?.message || 'Не удалось загрузить историю тестирований.'
    }
  } finally {
    if (requestId === protocolsRequestId) isLoadingList.value = false
  }
}

async function openProtocol(sessionCode) {
  if (isLoadingDetail.value) return
  const requestId = ++detailRequestId
  compareRequestId += 1
  isLoadingCompare.value = false
  comparedProtocols.value = null
  isLoadingDetail.value = true
  loadingSessionCode.value = sessionCode
  detailError.value = ''

  try {
    const protocol = await getProtocol(sessionCode)
    if (requestId === detailRequestId) {
      selectedProtocol.value = protocol
    }
  } catch (err) {
    if (requestId === detailRequestId) {
      detailError.value = err?.message || `Не удалось загрузить протокол ${sessionCode}.`
    }
  } finally {
    if (requestId === detailRequestId) {
      isLoadingDetail.value = false
      loadingSessionCode.value = ''
    }
  }
}

function closeProtocolDetail() {
  detailRequestId += 1
  selectedProtocol.value = null
  isLoadingDetail.value = false
  loadingSessionCode.value = ''
  isDownloadingReport.value = false
  detailError.value = ''
}

function toggleCompareMode() {
  if (items.value.length < 2 && !isCompareMode.value) return
  isCompareMode.value = !isCompareMode.value
  selectedCompareCodes.value = []
  detailError.value = ''
}

function toggleCompareSelection(sessionCode) {
  if (isLoadingCompare.value) return
  const idx = selectedCompareCodes.value.indexOf(sessionCode)
  if (idx >= 0) {
    selectedCompareCodes.value = selectedCompareCodes.value.filter((code) => code !== sessionCode)
    return
  }
  if (selectedCompareCodes.value.length >= 2) return
  selectedCompareCodes.value = [...selectedCompareCodes.value, sessionCode]
}

async function runCompare() {
  if (selectedCompareCodes.value.length !== 2 || isLoadingCompare.value) return
  const requestId = ++compareRequestId
  const [codeA, codeB] = selectedCompareCodes.value
  isLoadingCompare.value = true
  detailError.value = ''
  try {
    const [protocolA, protocolB] = await Promise.all([getProtocol(codeA), getProtocol(codeB)])
    if (requestId === compareRequestId) {
      comparedProtocols.value = [protocolA, protocolB]
    }
  } catch (err) {
    if (requestId === compareRequestId) {
      detailError.value = err?.message || 'Не удалось загрузить протоколы для сравнения.'
    }
  } finally {
    if (requestId === compareRequestId) {
      isLoadingCompare.value = false
    }
  }
}

function closeCompare() {
  compareRequestId += 1
  comparedProtocols.value = null
  isLoadingCompare.value = false
  detailError.value = ''
}

async function downloadReport() {
  if (!selectedProtocol.value || isDownloadingReport.value) return
  const requestId = detailRequestId
  const { session_code: sessionCode, protocol_code: protocolCode } = selectedProtocol.value
  isDownloadingReport.value = true
  detailError.value = ''
  try {
    await downloadProtocolReportPdf({
      sessionCode,
      isAdmin: false,
      protocolCode,
    })
  } catch (err) {
    if (requestId === detailRequestId) {
      detailError.value = err?.message || 'Не удалось сформировать отчёт.'
    }
  } finally {
    if (requestId === detailRequestId) {
      isDownloadingReport.value = false
    }
  }
}

onMounted(() => {
  loadProtocols()
})
</script>

<template>
  <div class="history-container">
    <!-- Экран сравнения -->
    <ProtocolCompare
      v-if="comparedProtocols"
      :protocol-a="comparedProtocols[0]"
      :protocol-b="comparedProtocols[1]"
      @back="closeCompare"
    />

    <!-- Экран просмотра протокола -->
    <section
      v-else-if="selectedProtocol"
      class="card detail-card"
      data-testid="protocol-detail"
    >
      <div class="detail-header">
        <div class="detail-title-group">
          <div class="detail-badges">
            <button
              type="button"
              class="btn btn-secondary btn-sm"
              data-testid="back-to-history-btn"
              @click="closeProtocolDetail"
            >
              ← Назад к списку
            </button>
            <button
              type="button"
              class="btn btn-primary btn-sm"
              data-testid="report-btn"
              :disabled="isDownloadingReport"
              @click="downloadReport"
            >
              {{ isDownloadingReport ? 'Формирование…' : 'Сформировать отчёт' }}
            </button>
            <span
              class="badge"
              :class="selectedProtocol.status === 'aborted' ? 'badge-aborted' : 'badge-completed'"
              data-testid="protocol-detail-status"
            >
              {{
                selectedProtocol.status_label ||
                (selectedProtocol.status === 'aborted' ? 'Прерван' : 'Завершён')
              }}
            </span>
          </div>

          <h2 class="detail-heading">Протокол тестирования</h2>

          <div class="detail-meta-row">
            <span class="mono code-chip">{{ selectedProtocol.session_code }}</span>
            <span class="mono code-chip">{{ selectedProtocol.protocol_code }}</span>
            <span class="meta-text">
              Испытуемый:
              <strong>{{
                selectedProtocol.subject?.display_name ||
                historySubject?.display_name ||
                'Пациент'
              }}</strong>
            </span>
          </div>

          <p class="detail-timestamps tabular-nums">
            {{ selectedProtocol.status === 'aborted' ? 'Тест прерван:' : 'Тест завершён:' }}
            {{ formatDateTime(selectedProtocol.tested_at) }} · Сохранён:
            {{ formatDateTime(selectedProtocol.saved_at) }}
          </p>
        </div>
      </div>

      <div
        v-if="detailError"
        class="alert alert-error"
        role="alert"
        data-testid="protocol-detail-error"
      >
        <span>{{ detailError }}</span>
        <button type="button" class="btn btn-secondary btn-sm" @click="detailError = ''">
          Скрыть
        </button>
      </div>

      <ProtocolSummary
        :conditions="selectedProtocol.conditions"
        :measurements="selectedProtocol.measurements"
        :total-duration-ms="selectedProtocol.total_duration_ms"
        :total-errors="selectedProtocol.total_errors"
        :indices="selectedProtocol.indices"
      />
    </section>

    <!-- Экран списка -->
    <section v-else class="card list-card" data-testid="history-view">
      <div class="list-header">
        <div>
          <h2 class="list-heading">История тестирований</h2>
          <p class="list-subtitle">
            Сохранённые протоколы испытуемого:
            <strong>{{
              historySubject?.display_name ||
              subject?.display_name ||
              'Пациент'
            }}</strong>
          </p>
        </div>

        <div class="list-header-actions">
          <button
            type="button"
            class="btn btn-secondary"
            data-testid="history-compare-toggle-btn"
            :disabled="isLoadingList || isLoadingCompare || (items.length < 2 && !isCompareMode)"
            @click="toggleCompareMode"
          >
            {{ isCompareMode ? 'Отменить сравнение' : 'Сравнить' }}
          </button>
          <button
            type="button"
            class="btn btn-secondary"
            data-testid="history-refresh-btn"
            :disabled="isLoadingList"
            @click="loadProtocols()"
          >
            {{ isLoadingList ? 'Загрузка…' : 'Обновить' }}
          </button>
        </div>
      </div>

      <div v-if="isCompareMode" class="compare-bar" data-testid="compare-bar">
        <span data-testid="compare-selected-count">
          Выбрано {{ selectedCompareCodes.length }} из 2 протоколов
        </span>
        <div class="compare-bar-actions">
          <button
            type="button"
            class="btn btn-primary btn-sm"
            data-testid="compare-run-btn"
            :disabled="selectedCompareCodes.length !== 2 || isLoadingCompare"
            @click="runCompare"
          >
            {{ isLoadingCompare ? 'Загрузка…' : 'Сравнить выбранные' }}
          </button>
          <button
            type="button"
            class="btn btn-secondary btn-sm"
            data-testid="compare-cancel-btn"
            :disabled="isLoadingCompare"
            @click="toggleCompareMode"
          >
            Отмена
          </button>
        </div>
      </div>

      <!-- Баннер ошибки загрузки протокола (список остаётся видимым, чтобы можно было выбрать другой) -->
      <div
        v-if="detailError"
        class="alert alert-error"
        role="alert"
        data-testid="protocol-detail-error"
      >
        <span>{{ detailError }}</span>
        <button type="button" class="btn btn-secondary btn-sm" @click="detailError = ''">
          Скрыть
        </button>
      </div>

      <!-- Состояние загрузки списка -->
      <div v-if="isLoadingList" class="state-box" data-testid="history-loading">
        Загрузка списка сохранённых протоколов…
      </div>

      <!-- Состояние ошибки списка (UC-04 A2) -->
      <div v-else-if="listError" class="alert alert-error" role="alert" data-testid="history-error">
        <span>{{ listError }}</span>
        <button
          type="button"
          class="btn btn-secondary"
          data-testid="history-retry-btn"
          @click="loadProtocols()"
        >
          Повторить
        </button>
      </div>

      <!-- Пустое состояние (UC-04 A1) -->
      <div v-else-if="items.length === 0" class="state-box empty-state" data-testid="history-empty">
        <p class="empty-title">История пуста</p>
        <p class="empty-subtitle">
          Завершённые и прерванные попытки появляются здесь автоматически.
        </p>
        <button type="button" class="btn btn-primary" @click="emit('go-to-test')">
          Перейти к тестированию
        </button>
      </div>

      <!-- Список сохранённых протоколов -->
      <div v-else class="protocol-list" data-testid="history-list">
        <template v-for="item in items" :key="item.session_code">
          <label
            v-if="isCompareMode"
            class="protocol-row protocol-row-compare"
            :class="{ 'is-selected': selectedCompareCodes.includes(item.session_code) }"
            :data-testid="`protocol-item-${item.session_code}`"
          >
            <div class="protocol-main">
              <div class="protocol-top-line">
                <input
                  type="checkbox"
                  class="compare-checkbox"
                  :data-testid="`compare-checkbox-${item.session_code}`"
                  :checked="selectedCompareCodes.includes(item.session_code)"
                  :disabled="
                    isLoadingCompare ||
                    (!selectedCompareCodes.includes(item.session_code) &&
                      selectedCompareCodes.length >= 2)
                  "
                  @change="toggleCompareSelection(item.session_code)"
                />
                <span
                  class="badge"
                  :class="item.status === 'aborted' ? 'badge-aborted' : 'badge-completed'"
                >
                  {{ item.status_label || (item.status === 'aborted' ? 'Прерван' : 'Завершён') }}
                </span>
                <span class="mono code-chip">{{ item.session_code }}</span>
                <span class="protocol-date tabular-nums">
                  {{ formatDateTime(item.tested_at || item.saved_at) }}
                </span>
              </div>
              <div class="protocol-sub-line">
                <span>Таблиц: {{ item.tables_completed ?? (item.status === 'aborted' ? 0 : 5) }}</span>
                <span class="mono">Протокол: {{ item.protocol_code }}</span>
              </div>
            </div>

            <div class="protocol-metrics">
              <div class="metric-pill">
                <span class="metric-label">Общее время</span>
                <strong class="tabular-nums">{{ formatSeconds(item.total_duration_ms) }}</strong>
              </div>
              <div class="metric-pill">
                <span class="metric-label">Ошибки</span>
                <strong class="tabular-nums">{{ item.total_errors }}</strong>
              </div>
              <span class="open-arrow">
                {{ selectedCompareCodes.includes(item.session_code) ? 'Выбрано' : 'Выбрать' }}
              </span>
            </div>
          </label>

          <button
            v-else
            type="button"
            class="protocol-row"
            :data-testid="`protocol-item-${item.session_code}`"
            :disabled="isLoadingDetail"
            @click="openProtocol(item.session_code)"
          >
            <div class="protocol-main">
              <div class="protocol-top-line">
                <span
                  class="badge"
                  :class="item.status === 'aborted' ? 'badge-aborted' : 'badge-completed'"
                >
                  {{ item.status_label || (item.status === 'aborted' ? 'Прерван' : 'Завершён') }}
                </span>
                <span class="mono code-chip">{{ item.session_code }}</span>
                <span class="protocol-date tabular-nums">
                  {{ formatDateTime(item.tested_at || item.saved_at) }}
                </span>
              </div>
              <div class="protocol-sub-line">
                <span>Таблиц: {{ item.tables_completed ?? (item.status === 'aborted' ? 0 : 5) }}</span>
                <span class="mono">Протокол: {{ item.protocol_code }}</span>
              </div>
            </div>

            <div class="protocol-metrics">
              <div class="metric-pill">
                <span class="metric-label">Общее время</span>
                <strong class="tabular-nums">{{ formatSeconds(item.total_duration_ms) }}</strong>
              </div>
              <div class="metric-pill">
                <span class="metric-label">Ошибки</span>
                <strong class="tabular-nums">{{ item.total_errors }}</strong>
              </div>
              <span class="open-arrow">
                {{ loadingSessionCode === item.session_code ? 'Загрузка…' : 'Открыть →' }}
              </span>
            </div>
          </button>
        </template>
      </div>
      <ProtocolPagination
        v-if="!isLoadingList && !listError"
        :offset="offset"
        :limit="PAGE_LIMIT"
        :total="total"
        :disabled="isLoadingDetail || isLoadingCompare"
        @change="loadProtocols"
      />
    </section>
  </div>
</template>

<style scoped>
.history-container {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.list-card,
.detail-card {
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
}

.list-header,
.detail-header {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 1rem;
  padding-bottom: 1rem;
  border-bottom: 1px solid var(--border-subtle);
}

.list-heading,
.detail-heading {
  margin: 0;
  font-size: 1.4rem;
  font-weight: 700;
}

.list-subtitle {
  margin: 0.35rem 0 0;
  color: var(--text-secondary);
  font-size: 0.9375rem;
}

.detail-title-group {
  display: flex;
  flex-direction: column;
  gap: 0.6rem;
}

.detail-badges {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.75rem;
}

.detail-meta-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.6rem;
}

.detail-timestamps {
  margin: 0;
  font-size: 0.875rem;
  color: var(--text-muted);
}

.meta-text {
  font-size: 0.9375rem;
  color: var(--text-secondary);
}

.code-chip {
  font-size: 0.82rem;
  color: var(--text-secondary);
  background-color: var(--bg-page);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 0.16rem 0.5rem;
}

.btn-sm {
  padding: 0.42rem 0.82rem;
  font-size: 0.875rem;
}

.state-box {
  background-color: var(--bg-page);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 2.25rem 1.25rem;
  text-align: center;
  color: var(--text-secondary);
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0.75rem;
}

.empty-title {
  margin: 0;
  font-size: 1.15rem;
  font-weight: 700;
  color: var(--text-primary);
}

.empty-subtitle {
  margin: 0;
  max-width: 48ch;
  font-size: 0.9375rem;
}

.protocol-list {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.protocol-row {
  width: 100%;
  text-align: left;
  background-color: var(--bg-page);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 1rem 1.125rem;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  cursor: pointer;
  transition:
    border-color 0.15s ease,
    background-color 0.15s ease;
}

.protocol-row:hover:not(:disabled) {
  border-color: var(--accent);
  background-color: #f9fbfb;
}

.protocol-row:focus-visible {
  outline: 3px solid var(--accent-ring);
  outline-offset: 2px;
}

.protocol-row:disabled {
  opacity: 0.65;
  cursor: wait;
}

.protocol-main {
  display: flex;
  flex-direction: column;
  gap: 0.45rem;
}

.protocol-top-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.6rem;
}

.protocol-date {
  font-size: 0.9375rem;
  font-weight: 600;
  color: var(--text-primary);
}

.protocol-sub-line {
  display: flex;
  flex-wrap: wrap;
  gap: 0.9rem;
  font-size: 0.85rem;
  color: var(--text-muted);
}

.protocol-metrics {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 1.1rem;
}

.metric-pill {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 0.1rem;
}

.metric-label {
  font-size: 0.75rem;
  color: var(--text-muted);
}

.open-arrow {
  font-weight: 600;
  font-size: 0.9rem;
  color: var(--accent);
}

.list-header-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.compare-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.75rem 1rem;
  border-radius: 10px;
  background-color: var(--bg-subtle, #f8fafc);
  border: 1px solid var(--border-subtle);
}

.compare-bar-actions {
  display: flex;
  gap: 0.5rem;
}

.compare-checkbox {
  width: 16px;
  height: 16px;
  accent-color: var(--accent);
}

.protocol-row.is-selected {
  border-color: var(--accent);
  background-color: rgba(59, 130, 246, 0.06);
}

@media (max-width: 640px) {
  .metric-pill {
    align-items: flex-start;
  }
}
</style>
