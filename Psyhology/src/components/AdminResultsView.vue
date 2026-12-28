<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import {
  getAdminPatientProtocols,
  getAdminProtocol,
  listAdminPatients,
} from '@/api/client'
import ProtocolPagination from '@/components/ProtocolPagination.vue'
import ProtocolSummary from '@/components/ProtocolSummary.vue'
import { downloadProtocolReportPdf } from '@/utils/download'
import { formatDateTime, formatSeconds } from '@/utils/format'

const props = defineProps({
  initialSubjectCode: {
    type: String,
    default: null,
  },
})

const patients = ref([])
const isLoadingPatients = ref(false)
const patientsError = ref('')

const selectedSubjectCode = ref('')
const protocolsSubject = ref(null)
const protocols = ref([])
const isLoadingProtocols = ref(false)
const protocolsError = ref('')
const PAGE_LIMIT = 50
const offset = ref(0)
const total = ref(0)
let protocolsRequestId = 0
let detailRequestId = 0

const selectedProtocol = ref(null)
const isLoadingDetail = ref(false)
const detailError = ref('')
const loadingSessionCode = ref('')
const isDownloadingReport = ref(false)

const selectedPatient = computed(() =>
  patients.value.find((p) => p.subject_code === selectedSubjectCode.value) || null,
)

async function loadPatientProtocols(subjectCode, pageOffset = 0) {
  const requestId = ++protocolsRequestId
  detailRequestId += 1
  isLoadingDetail.value = false
  loadingSessionCode.value = ''
  isDownloadingReport.value = false
  offset.value = pageOffset
  total.value = 0
  selectedProtocol.value = null
  detailError.value = ''
  if (!subjectCode) {
    protocols.value = []
    protocolsSubject.value = null
    return
  }

  isLoadingProtocols.value = true
  protocolsError.value = ''
  try {
    const data = await getAdminPatientProtocols(subjectCode, { limit: PAGE_LIMIT, offset: pageOffset })
    if (requestId !== protocolsRequestId) return
    protocols.value = Array.isArray(data?.items) ? data.items : []
    protocolsSubject.value = data?.subject || null
    total.value = data.total
  } catch (err) {
    if (requestId === protocolsRequestId) {
      protocolsError.value = err?.message || 'Не удалось загрузить протоколы пациента.'
    }
  } finally {
    if (requestId === protocolsRequestId) isLoadingProtocols.value = false
  }
}

async function loadPatients() {
  isLoadingPatients.value = true
  patientsError.value = ''

  try {
    const res = await listAdminPatients({ includeArchived: true })
    patients.value = Array.isArray(res?.items) ? res.items : []

    if (
      props.initialSubjectCode &&
      patients.value.some((p) => p.subject_code === props.initialSubjectCode)
    ) {
      selectedSubjectCode.value = props.initialSubjectCode
    } else if (
      selectedSubjectCode.value &&
      patients.value.some((p) => p.subject_code === selectedSubjectCode.value)
    ) {
      // Сохраняем текущий выбор
    } else {
      selectedSubjectCode.value = patients.value[0]?.subject_code || ''
    }

    if (selectedSubjectCode.value) {
      loadPatientProtocols(selectedSubjectCode.value)
    }
  } catch (err) {
    patientsError.value = err?.message || 'Не удалось загрузить список пациентов.'
  } finally {
    isLoadingPatients.value = false
  }
}

async function openProtocol(sessionCode) {
  if (isLoadingDetail.value) return
  const requestId = ++detailRequestId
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

function handlePatientChange() {
  loadPatientProtocols(selectedSubjectCode.value)
}

watch(
  () => props.initialSubjectCode,
  (nextCode) => {
    if (nextCode && patients.value.some((p) => p.subject_code === nextCode)) {
      selectedSubjectCode.value = nextCode
      loadPatientProtocols(nextCode)
    }
  },
)

onMounted(() => {
  loadPatients()
})
</script>

<template>
  <div class="admin-results-stack" data-testid="admin-results-view">
    <section
      v-if="selectedProtocol"
      class="card detail-card"
      data-testid="admin-protocol-detail"
    >
      <div class="detail-header">
        <div class="detail-badges">
          <button
            type="button"
            class="btn btn-secondary btn-sm"
            data-testid="admin-back-to-list-btn"
            @click="closeProtocolDetail"
          >
            ← Назад к списку протоколов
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
            Пациент:
            <strong>{{
              selectedProtocol.subject?.display_name ||
              protocolsSubject?.display_name ||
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

    <section v-else class="card panel-card">
      <div class="panel-header">
        <div>
          <h2 class="panel-title">Результаты пациентов</h2>
          <p class="panel-subtitle">
            Выберите пациента для просмотра его сохранённых протоколов (включая архивных).
          </p>
        </div>
      </div>

      <div v-if="isLoadingPatients" class="state-box">Загрузка списка пациентов…</div>

      <div v-else-if="patientsError" class="alert alert-error" role="alert">
        <span>{{ patientsError }}</span>
        <button type="button" class="btn btn-secondary btn-sm" @click="loadPatients">
          Повторить
        </button>
      </div>

      <div v-else-if="patients.length === 0" class="state-box">
        Нет созданных пациентов. Сначала создайте пациента во вкладке «Пациенты».
      </div>

      <template v-else>
        <div class="selector-row">
          <label class="field-label" for="admin-patient-select">Пациент</label>
          <select
            id="admin-patient-select"
            v-model="selectedSubjectCode"
            class="select-input"
            data-testid="admin-patient-select"
            @change="handlePatientChange"
          >
            <option v-for="p in patients" :key="p.subject_code" :value="p.subject_code">
              {{ p.display_name }} ({{ p.username || p.subject_code }}){{ p.is_archived ? ' [Архив]' : '' }}
            </option>
          </select>
          <button
            type="button"
            class="btn btn-secondary btn-sm"
            :disabled="isLoadingProtocols"
            @click="loadPatientProtocols(selectedSubjectCode, offset)"
          >
            Обновить
          </button>
        </div>

        <div v-if="detailError" class="alert alert-error" role="alert">
          <span>{{ detailError }}</span>
        </div>

        <div v-if="isLoadingProtocols" class="state-box">Загрузка протоколов пациента…</div>

        <div v-else-if="protocolsError" class="alert alert-error" role="alert">
          <span>{{ protocolsError }}</span>
          <button
            type="button"
            class="btn btn-secondary btn-sm"
            @click="loadPatientProtocols(selectedSubjectCode, offset)"
          >
            Повторить
          </button>
        </div>

        <div v-else-if="protocols.length === 0" class="state-box" data-testid="admin-protocols-empty">
          У пациента <strong>{{ selectedPatient?.display_name }}</strong> пока нет сохранённых протоколов.
        </div>

        <div v-else class="protocol-list" data-testid="admin-protocols-list">
          <button
            v-for="item in protocols"
            :key="item.session_code"
            type="button"
            class="protocol-row"
            :data-testid="`admin-protocol-item-${item.session_code}`"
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
        </div>
        <ProtocolPagination
          v-if="!isLoadingProtocols && !protocolsError"
          :offset="offset"
          :limit="PAGE_LIMIT"
          :total="total"
          :disabled="isLoadingDetail"
          @change="loadPatientProtocols(selectedSubjectCode, $event)"
        />
      </template>
    </section>
  </div>
</template>

<style scoped>
.admin-results-stack {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.panel-card,
.detail-card {
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
}

.panel-header,
.detail-header {
  display: flex;
  flex-direction: column;
  gap: 0.55rem;
  padding-bottom: 1rem;
  border-bottom: 1px solid var(--border-subtle);
}

.panel-title {
  margin: 0;
  font-size: 1.4rem;
  font-weight: 700;
}

.panel-subtitle {
  margin: 0;
  color: var(--text-secondary);
  font-size: 0.9375rem;
}

.selector-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.75rem;
}

.field-label {
  font-size: 0.9rem;
  font-weight: 600;
  color: var(--text-secondary);
}

.select-input {
  flex: 1 1 260px;
  padding: 0.55rem 0.75rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-sm);
  background-color: var(--bg-surface);
  color: var(--text-primary);
  font: inherit;
  font-size: 0.9375rem;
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

.state-box {
  background-color: var(--bg-page);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 1.75rem 1.25rem;
  text-align: center;
  color: var(--text-secondary);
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
}

.protocol-row:hover:not(:disabled) {
  border-color: var(--accent);
  background-color: #f9fbfb;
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

.btn-sm {
  padding: 0.42rem 0.82rem;
  font-size: 0.875rem;
}
</style>
