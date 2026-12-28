<script setup>
import { computed, onMounted, ref } from 'vue'
import {
  getAdminProtocol,
  getAdminProtocolsSummary,
  listAdminPatients,
} from '@/api/client'
import ProtocolCompare from '@/components/ProtocolCompare.vue'
import ProtocolPagination from '@/components/ProtocolPagination.vue'
import ProtocolSummary from '@/components/ProtocolSummary.vue'
import { downloadCompareReportPdf, downloadProtocolReportPdf } from '@/utils/download'
import { formatDateTime, formatSeconds } from '@/utils/format'

const PAGE_LIMIT = 50

const patients = ref([])
const patientsError = ref('')
const isLoadingPatients = ref(false)
const subjectCode = ref('')
const dateFrom = ref('')
const dateTo = ref('')
const includeArchived = ref(true)
const includeCompleted = ref(true)
const includeAborted = ref(false)
const offset = ref(0)

const isLoading = ref(false)
const loadError = ref('')
const dateRangeError = ref('')
const summary = ref(null)
let summaryRequestId = 0
let detailRequestId = 0
let compareRequestId = 0

const selectedProtocol = ref(null)
const isLoadingDetail = ref(false)
const detailError = ref('')
const loadingSessionCode = ref('')
const isDownloadingReport = ref(false)

const isCompareMode = ref(false)
const selectedCompareItems = ref([])
const comparedProtocols = ref(null)
const isLoadingCompare = ref(false)
const isDownloadingCompareReport = ref(false)
const compareReportError = ref('')

const averages = computed(() => summary.value?.averages || null)
const items = computed(() => summary.value?.items || [])
const total = computed(() => summary.value?.total ?? 0)

const averageCards = computed(() => {
  const avg = averages.value
  const hasRows = Boolean(avg && avg.protocols_count > 0)
  return [
    { key: 't1', testid: 'avg-t1', label: 'T₁ среднее', value: hasRows ? formatAvgMs(avg.avg_t1_ms) : '—' },
    { key: 't2', testid: 'avg-t2', label: 'T₂ среднее', value: hasRows ? formatAvgMs(avg.avg_t2_ms) : '—' },
    { key: 't3', testid: 'avg-t3', label: 'T₃ среднее', value: hasRows ? formatAvgMs(avg.avg_t3_ms) : '—' },
    { key: 't4', testid: 'avg-t4', label: 'T₄ среднее', value: hasRows ? formatAvgMs(avg.avg_t4_ms) : '—' },
    { key: 't5', testid: 'avg-t5', label: 'T₅ среднее', value: hasRows ? formatAvgMs(avg.avg_t5_ms) : '—' },
    {
      key: 'total',
      testid: 'avg-total-duration',
      label: 'Итого среднее',
      value: hasRows ? formatAvgMs(avg.avg_total_duration_ms) : '—',
    },
    {
      key: 'errors',
      testid: 'avg-total-errors',
      label: 'Ошибки среднее',
      value: hasRows ? formatFloat(avg.avg_total_errors) : '—',
    },
    {
      key: 'er',
      testid: 'avg-er',
      label: 'ЭР среднее',
      value: hasRows ? formatFloat(avg.avg_er, ' с') : '—',
    },
    { key: 'vr', testid: 'avg-vr', label: 'ВР среднее', value: hasRows ? formatFloat(avg.avg_vr) : '—' },
    { key: 'pu', testid: 'avg-pu', label: 'ПУ среднее', value: hasRows ? formatFloat(avg.avg_pu) : '—' },
  ]
})

function formatAvgMs(value) {
  if (typeof value !== 'number' || Number.isNaN(value)) return '—'
  return formatSeconds(Math.round(value))
}

function formatFloat(value, suffix = '') {
  if (typeof value !== 'number' || Number.isNaN(value)) return '—'
  return `${value.toFixed(2)}${suffix}`
}

async function loadPatientsForFilter() {
  if (isLoadingPatients.value) return
  isLoadingPatients.value = true
  patientsError.value = ''
  try {
    const res = await listAdminPatients({ includeArchived: true })
    patients.value = Array.isArray(res?.items) ? res.items : []
  } catch (err) {
    patientsError.value = err?.message || 'Не удалось загрузить список пациентов.'
  } finally {
    isLoadingPatients.value = false
  }
}

async function loadSummary(resetOffset = false, { invalidateDetail = false } = {}) {
  const requestId = ++summaryRequestId
  if (dateFrom.value && dateTo.value && dateFrom.value > dateTo.value) {
    dateRangeError.value = 'Дата начала периода не может быть позже даты окончания.'
    isLoading.value = false
    return
  }

  if (invalidateDetail) {
    detailRequestId += 1
    isLoadingDetail.value = false
    loadingSessionCode.value = ''
    isDownloadingReport.value = false
    detailError.value = ''
  }

  summary.value = null
  loadError.value = ''
  dateRangeError.value = ''
  if (resetOffset) {
    offset.value = 0
  }

  isLoading.value = true
  try {
    const data = await getAdminProtocolsSummary({
      subjectCode: subjectCode.value,
      dateFrom: dateFrom.value,
      dateTo: dateTo.value,
      includeArchived: includeArchived.value,
      includeCompleted: includeCompleted.value,
      includeAborted: includeAborted.value,
      limit: PAGE_LIMIT,
      offset: offset.value,
    })
    if (requestId === summaryRequestId) summary.value = data
  } catch (err) {
    if (requestId === summaryRequestId) {
      loadError.value = err?.message || 'Не удалось загрузить сводку результатов.'
    }
  } finally {
    if (requestId === summaryRequestId) isLoading.value = false
  }
}

function handlePatientFilterChange() {
  const chosen = patients.value.find((p) => p.subject_code === subjectCode.value)
  if (chosen?.is_archived) {
    includeArchived.value = true
  }
  loadSummary(true, { invalidateDetail: true })
}

function handleIncludeArchivedChange() {
  if (!includeArchived.value && subjectCode.value) {
    const chosen = patients.value.find((p) => p.subject_code === subjectCode.value)
    if (chosen?.is_archived) {
      subjectCode.value = ''
    }
  }
  loadSummary(true, { invalidateDetail: true })
}

function handleFilterChange() {
  loadSummary(true, { invalidateDetail: true })
}

function resetFilters() {
  subjectCode.value = ''
  dateFrom.value = ''
  dateTo.value = ''
  includeArchived.value = true
  includeCompleted.value = true
  includeAborted.value = false
  dateRangeError.value = ''
  loadSummary(true, { invalidateDetail: true })
}

function changePage(pageOffset) {
  offset.value = pageOffset
  loadSummary(false, { invalidateDetail: true })
}

async function openProtocol(sessionCode) {
  if (isLoadingDetail.value || isLoadingCompare.value) return
  const requestId = ++detailRequestId
  compareRequestId += 1
  isLoadingCompare.value = false
  comparedProtocols.value = null
  isDownloadingCompareReport.value = false
  compareReportError.value = ''
  isLoadingDetail.value = true
  loadingSessionCode.value = sessionCode
  detailError.value = ''

  try {
    const protocol = await getAdminProtocol(sessionCode)
    if (requestId === detailRequestId) selectedProtocol.value = protocol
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

function isSelectedForCompare(sessionCode) {
  return selectedCompareItems.value.some((item) => item.session_code === sessionCode)
}

function toggleCompareMode() {
  if (isLoadingCompare.value) return
  compareRequestId += 1
  isCompareMode.value = !isCompareMode.value
  selectedCompareItems.value = []
  comparedProtocols.value = null
  isLoadingCompare.value = false
  isDownloadingCompareReport.value = false
  compareReportError.value = ''
  detailError.value = ''
}

function removeCompareItem(sessionCode) {
  if (isLoadingCompare.value) return
  selectedCompareItems.value = selectedCompareItems.value.filter(
    (item) => item.session_code !== sessionCode,
  )
}

function toggleCompareSelection(row) {
  if (isLoadingCompare.value) return
  if (isSelectedForCompare(row.session_code)) {
    removeCompareItem(row.session_code)
    return
  }
  if (selectedCompareItems.value.length >= 2) return
  selectedCompareItems.value = [
    ...selectedCompareItems.value,
    {
      session_code: row.session_code,
      protocol_code: row.protocol_code,
      display_name: row.display_name,
      subject_code: row.subject_code,
      tested_at: row.tested_at,
      status: row.status || 'completed',
      status_label: row.status_label || (row.status === 'aborted' ? 'Прерван' : 'Завершён'),
    },
  ]
}

async function runCompare() {
  if (selectedCompareItems.value.length !== 2 || isLoadingCompare.value) return
  const requestId = ++compareRequestId
  const [itemA, itemB] = selectedCompareItems.value
  detailRequestId += 1
  selectedProtocol.value = null
  isLoadingDetail.value = false
  loadingSessionCode.value = ''
  isDownloadingReport.value = false
  isLoadingCompare.value = true
  isDownloadingCompareReport.value = false
  compareReportError.value = ''
  detailError.value = ''

  try {
    const [protocolA, protocolB] = await Promise.all([
      getAdminProtocol(itemA.session_code),
      getAdminProtocol(itemB.session_code),
    ])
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
  isDownloadingCompareReport.value = false
  compareReportError.value = ''
  detailError.value = ''
}

async function downloadCompareReport() {
  if (!comparedProtocols.value || isDownloadingCompareReport.value) return
  const requestId = compareRequestId
  const sessionA = comparedProtocols.value[0].session_code
  const sessionB = comparedProtocols.value[1].session_code
  isDownloadingCompareReport.value = true
  compareReportError.value = ''
  try {
    await downloadCompareReportPdf({ sessionA, sessionB })
  } catch (err) {
    if (requestId === compareRequestId) {
      compareReportError.value = err?.message || 'Не удалось сформировать отчёт сравнения.'
    }
  } finally {
    if (requestId === compareRequestId) {
      isDownloadingCompareReport.value = false
    }
  }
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
      isAdmin: true,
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
  loadPatientsForFilter()
  loadSummary(true)
})
</script>

<template>
  <div class="all-results-stack" data-testid="admin-all-results-view">
    <ProtocolCompare
      v-if="comparedProtocols"
      :protocol-a="comparedProtocols[0]"
      :protocol-b="comparedProtocols[1]"
      :show-subject-meta="true"
      :can-download-report="true"
      :is-downloading-report="isDownloadingCompareReport"
      :report-error="compareReportError"
      @download-report="downloadCompareReport"
      @back="closeCompare"
    />

    <section
      v-else-if="selectedProtocol"
      class="card detail-card"
      data-testid="admin-all-protocol-detail"
    >
      <div class="detail-header">
        <div class="detail-badges">
          <button
            type="button"
            class="btn btn-secondary btn-sm"
            data-testid="summary-back-to-list-btn"
            @click="closeProtocolDetail"
          >
            ← Назад ко всем результатам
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
          >
            {{
              selectedProtocol.status_label ||
              (selectedProtocol.status === 'aborted' ? 'Прерван' : 'Завершён')
            }}
          </span>
        </div>

        <h2 class="panel-title">Протокол пациента</h2>

        <div class="detail-meta-row">
          <span class="mono code-chip">{{ selectedProtocol.session_code }}</span>
          <span class="mono code-chip">{{ selectedProtocol.protocol_code }}</span>
          <span class="meta-text">
            Пациент: <strong>{{ selectedProtocol.subject?.display_name || 'Пациент' }}</strong>
          </span>
        </div>

        <p class="detail-timestamps tabular-nums">
          {{ selectedProtocol.status === 'aborted' ? 'Тест прерван:' : 'Тест завершён:' }}
          {{ formatDateTime(selectedProtocol.tested_at) }} · Сохранён:
          {{ formatDateTime(selectedProtocol.saved_at) }}
        </p>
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

    <template v-else>
      <section class="card panel-card">
        <div class="panel-header">
          <div>
            <h2 class="panel-title">Все результаты и усреднение</h2>
            <p class="panel-subtitle">
              Сводка всех сохранённых протоколов с расчётом средних значений по выбранной выборке.
            </p>
          </div>
          <div class="panel-header-actions">
            <button
              type="button"
              class="btn btn-secondary btn-sm"
              data-testid="all-results-compare-toggle-btn"
              :disabled="isLoadingCompare"
              @click="toggleCompareMode"
            >
              {{ isCompareMode ? 'Отменить сравнение' : 'Сравнить' }}
            </button>
            <button
              type="button"
              class="btn btn-secondary btn-sm"
              :disabled="isLoading"
              @click="loadSummary(false)"
            >
              Обновить
            </button>
          </div>
        </div>

        <div
          v-if="patientsError"
          class="alert alert-error"
          role="alert"
          data-testid="summary-patients-error"
        >
          <span>{{ patientsError }}</span>
          <button
            type="button"
            class="btn btn-secondary btn-sm"
            data-testid="summary-patients-retry"
            @click="loadPatientsForFilter"
          >
            Повторить загрузку пациентов
          </button>
        </div>
        <div class="filters-grid">
          <div class="filter-field">
            <label class="field-label" for="summary-patient-select">Пациент</label>
            <select
              id="summary-patient-select"
              v-model="subjectCode"
              class="filter-input"
              data-testid="summary-patient-filter"
              :disabled="isLoadingPatients"
              @change="handlePatientFilterChange"
            >
              <option value="">Все пациенты</option>
              <option v-for="p in patients" :key="p.subject_code" :value="p.subject_code">
                {{ p.display_name }} ({{ p.username || p.subject_code }}){{ p.is_archived ? ' [Архив]' : '' }}
              </option>
            </select>
          </div>

          <div class="filter-field">
            <label class="field-label" for="summary-date-from">Дата с (UTC)</label>
            <input
              id="summary-date-from"
              v-model="dateFrom"
              type="date"
              class="filter-input"
              data-testid="summary-date-from"
              @change="handleFilterChange"
            />
          </div>

          <div class="filter-field">
            <label class="field-label" for="summary-date-to">Дата по (UTC)</label>
            <input
              id="summary-date-to"
              v-model="dateTo"
              type="date"
              class="filter-input"
              data-testid="summary-date-to"
              @change="handleFilterChange"
            />
          </div>
        </div>

        <div class="filter-actions">
          <div class="filter-checkboxes">
            <label class="checkbox-label">
              <input
                v-model="includeCompleted"
                type="checkbox"
                data-testid="filter-include-completed"
                @change="handleFilterChange"
              />
              <span>Завершённые</span>
            </label>
            <label class="checkbox-label">
              <input
                v-model="includeAborted"
                type="checkbox"
                data-testid="filter-include-aborted"
                @change="handleFilterChange"
              />
              <span>Прерванные</span>
            </label>
            <label class="checkbox-label">
              <input
                v-model="includeArchived"
                type="checkbox"
                data-testid="summary-include-archived"
                @change="handleIncludeArchivedChange"
              />
              <span>Показывать архивных</span>
            </label>
          </div>
          <button
            type="button"
            class="btn btn-secondary btn-sm"
            data-testid="summary-reset-filters-btn"
            @click="resetFilters"
          >
            Сбросить фильтры
          </button>
        </div>

        <div v-if="isCompareMode" class="compare-bar" data-testid="compare-bar">
          <div class="compare-bar-selection">
            <span class="compare-count" data-testid="compare-selected-count">
              Выбрано {{ selectedCompareItems.length }} из 2 протоколов
            </span>
            <div v-if="selectedCompareItems.length > 0" class="compare-chips">
              <span
                v-for="item in selectedCompareItems"
                :key="item.session_code"
                class="compare-chip"
                :data-testid="`compare-chip-${item.session_code}`"
              >
                <span class="compare-chip-text">
                  <strong>{{ item.display_name }}</strong>
                  <span class="mono">{{ item.protocol_code }}</span>
                  <span
                    class="badge"
                    :class="item.status === 'aborted' ? 'badge-aborted' : 'badge-completed'"
                  >
                    {{ item.status_label }}
                  </span>
                </span>
                <button
                  type="button"
                  class="compare-chip-remove"
                  :aria-label="`Убрать ${item.display_name} ${item.protocol_code}`"
                  :data-testid="`compare-remove-${item.session_code}`"
                  :disabled="isLoadingCompare"
                  @click="removeCompareItem(item.session_code)"
                >
                  ×
                </button>
              </span>
            </div>
          </div>
          <div class="compare-bar-actions">
            <button
              type="button"
              class="btn btn-primary btn-sm"
              data-testid="compare-run-btn"
              :disabled="selectedCompareItems.length !== 2 || isLoadingCompare"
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

        <div v-if="dateRangeError" class="alert alert-warning" role="alert" data-testid="summary-date-error">
          <span>{{ dateRangeError }}</span>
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
      </section>

      <section v-if="!loadError" class="card panel-card" data-testid="admin-summary-averages">
        <div class="averages-header">
          <h3 class="section-heading">Средние показатели по выборке</h3>
          <span class="badge badge-neutral tabular-nums" data-testid="avg-protocols-count">
            Протоколов: {{ averages?.protocols_count ?? 0 }}
          </span>
        </div>

        <div class="averages-grid">
          <div v-for="card in averageCards" :key="card.key" class="avg-tile">
            <span class="avg-label">{{ card.label }}</span>
            <span class="avg-value tabular-nums" :data-testid="card.testid">{{ card.value }}</span>
          </div>
        </div>
      </section>

      <section class="card panel-card">
        <div v-if="isLoading" class="state-box">Загрузка сводки результатов…</div>

        <div v-else-if="loadError" class="alert alert-error" role="alert">
          <span>{{ loadError }}</span>
          <button type="button" class="btn btn-secondary btn-sm" @click="loadSummary(false)">
            Повторить
          </button>
        </div>

        <div v-else-if="items.length === 0" class="state-box" data-testid="admin-summary-empty">
          По заданным фильтрам сохранённых протоколов не найдено.
        </div>

        <template v-else>
          <div class="table-scroll">
            <table class="summary-table" data-testid="admin-summary-table">
              <thead>
                <tr>
                  <th v-if="isCompareMode" class="checkbox-col"></th>
                  <th>Дата (UTC)</th>
                  <th>Пациент</th>
                  <th>Статус</th>
                  <th>T₁</th>
                  <th>T₂</th>
                  <th>T₃</th>
                  <th>T₄</th>
                  <th>T₅</th>
                  <th>Итого</th>
                  <th>Ошибки</th>
                  <th>ЭР</th>
                  <th>ВР</th>
                  <th>ПУ</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="row in items"
                  :key="row.protocol_code"
                  :class="{ 'row-selected': isCompareMode && isSelectedForCompare(row.session_code) }"
                >
                  <td v-if="isCompareMode" class="checkbox-col">
                    <input
                      type="checkbox"
                      class="compare-checkbox"
                      :data-testid="`summary-compare-checkbox-${row.session_code}`"
                      :aria-label="`Выбрать ${row.display_name} ${row.protocol_code} для сравнения`"
                      :checked="isSelectedForCompare(row.session_code)"
                      :disabled="
                        isLoadingCompare ||
                        (!isSelectedForCompare(row.session_code) && selectedCompareItems.length >= 2)
                      "
                      @change="toggleCompareSelection(row)"
                    />
                  </td>
                  <td class="tabular-nums date-cell">{{ formatDateTime(row.tested_at, 'UTC') }}</td>
                  <td>
                    <div class="patient-cell">
                      <strong>{{ row.display_name }}</strong>
                      <span class="patient-sub mono">
                        {{ row.username || row.subject_code }}
                        <span v-if="row.is_archived" class="archived-tag">[Архив]</span>
                      </span>
                    </div>
                  </td>
                  <td>
                    <div class="status-cell">
                      <span
                        class="badge status-badge"
                        :class="row.status === 'aborted' ? 'badge-aborted' : 'badge-completed'"
                      >
                        {{ row.status_label || (row.status === 'aborted' ? 'Прерван' : 'Завершён') }}
                      </span>
                      <span v-if="row.status === 'aborted'" class="status-tables-hint tabular-nums">
                        {{ row.tables_completed ?? 0 }}/5 табл.
                      </span>
                    </div>
                  </td>
                  <td class="tabular-nums">{{ formatSeconds(row.t1_ms) }}</td>
                  <td class="tabular-nums">{{ formatSeconds(row.t2_ms) }}</td>
                  <td class="tabular-nums">{{ formatSeconds(row.t3_ms) }}</td>
                  <td class="tabular-nums">{{ formatSeconds(row.t4_ms) }}</td>
                  <td class="tabular-nums">{{ formatSeconds(row.t5_ms) }}</td>
                  <td class="tabular-nums"><strong>{{ formatSeconds(row.total_duration_ms) }}</strong></td>
                  <td class="tabular-nums">{{ row.total_errors }}</td>
                  <td class="tabular-nums">{{ formatFloat(row.er, ' с') }}</td>
                  <td class="tabular-nums">{{ formatFloat(row.vr) }}</td>
                  <td class="tabular-nums">{{ formatFloat(row.pu) }}</td>
                  <td>
                    <button
                      type="button"
                      class="btn btn-secondary btn-sm"
                      data-testid="summary-open-protocol-btn"
                      :disabled="isLoadingDetail || isLoadingCompare"
                      @click="openProtocol(row.session_code)"
                    >
                      {{ isLoadingDetail && loadingSessionCode === row.session_code ? '…' : 'Протокол' }}
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

        </template>
        <ProtocolPagination
          v-if="summary && !isLoading && !loadError"
          :offset="offset"
          :limit="PAGE_LIMIT"
          :total="total"
          :disabled="isLoadingDetail || isLoadingCompare"
          @change="changePage"
        />
      </section>
    </template>
  </div>
</template>

<style scoped>
.all-results-stack {
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
}

.panel-card,
.detail-card {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.panel-header,
.averages-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
}

.panel-header-actions {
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
  border-radius: var(--radius-md);
  background-color: var(--bg-subtle);
  border: 1px solid var(--border-subtle);
}

.compare-bar-selection {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.65rem;
}

.compare-count {
  font-size: 0.88rem;
  color: var(--text-secondary);
}

.compare-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.compare-chip {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.25rem 0.45rem 0.25rem 0.65rem;
  border-radius: 999px;
  background-color: var(--bg-surface);
  border: 1px solid var(--border-strong);
  font-size: 0.82rem;
}

.compare-chip-text {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
}

.compare-chip-remove {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.2rem;
  height: 1.2rem;
  padding: 0;
  border: none;
  border-radius: 999px;
  background: transparent;
  color: var(--text-secondary);
  font-size: 1rem;
  line-height: 1;
  cursor: pointer;
}

.compare-chip-remove:hover:not(:disabled) {
  background-color: var(--bg-subtle);
  color: var(--text-primary);
}

.compare-chip-remove:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.compare-bar-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.checkbox-col {
  width: 2.5rem;
  text-align: center;
}

.compare-checkbox {
  width: 16px;
  height: 16px;
  accent-color: var(--accent);
  cursor: pointer;
}

.summary-table tbody tr.row-selected td {
  background-color: rgba(59, 130, 246, 0.06);
}

.panel-title {
  margin: 0;
  font-size: 1.3rem;
}

.panel-subtitle {
  margin: 0.25rem 0 0;
  font-size: 0.92rem;
  color: var(--text-secondary);
}

.section-heading {
  margin: 0;
  font-size: 1.08rem;
}

.filters-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
  gap: 0.85rem;
  align-items: end;
}

.filter-field {
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
}

.field-label {
  font-size: 0.85rem;
  font-weight: 600;
  color: var(--text-secondary);
}

.filter-input {
  width: 100%;
  padding: 0.55rem 0.75rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-sm);
  font: inherit;
  background-color: var(--bg-surface);
  color: var(--text-primary);
}

.filter-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem 1rem;
  min-height: 2.35rem;
}

.filter-checkboxes {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.65rem 1.15rem;
}

.checkbox-label {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  font-size: 0.88rem;
  color: var(--text-secondary);
  cursor: pointer;
}

.averages-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
  gap: 0.65rem;
}

.avg-tile {
  background-color: var(--bg-page);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 0.65rem 0.75rem;
  display: flex;
  flex-direction: column;
  gap: 0.2rem;
}

.avg-label {
  font-size: 0.78rem;
  color: var(--text-muted);
}

.avg-value {
  font-size: 1rem;
  font-weight: 700;
  color: var(--text-primary);
}

.table-scroll {
  overflow-x: auto;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
}

.summary-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.875rem;
  text-align: left;
  white-space: nowrap;
}

.summary-table th,
.summary-table td {
  padding: 0.65rem 0.7rem;
  border-bottom: 1px solid var(--border-subtle);
}

.summary-table thead th {
  background-color: var(--bg-subtle);
  color: var(--text-secondary);
  font-weight: 600;
  font-size: 0.8rem;
}

.summary-table tbody tr:last-child td {
  border-bottom: none;
}

.date-cell {
  color: var(--text-secondary);
}

.patient-cell {
  display: flex;
  flex-direction: column;
  gap: 0.1rem;
}

.patient-sub {
  font-size: 0.78rem;
  color: var(--text-muted);
}

.archived-tag {
  color: var(--text-secondary);
  font-weight: 600;
}

.status-cell {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 0.2rem;
}

.status-badge {
  font-size: 0.78rem;
  padding: 0.16rem 0.52rem;
}

.status-tables-hint {
  font-size: 0.74rem;
  color: var(--text-muted);
}

.state-box {
  padding: 1.5rem;
  text-align: center;
  color: var(--text-secondary);
  background-color: var(--bg-page);
  border: 1px dashed var(--border-strong);
  border-radius: var(--radius-md);
}

.detail-header {
  display: flex;
  flex-direction: column;
  gap: 0.55rem;
  padding-bottom: 1rem;
  border-bottom: 1px solid var(--border-subtle);
}

.detail-badges,
.detail-meta-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.6rem;
}

.code-chip {
  font-size: 0.82rem;
  background-color: var(--bg-page);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 0.16rem 0.45rem;
}

.detail-timestamps {
  margin: 0;
  font-size: 0.86rem;
  color: var(--text-secondary);
}
</style>
