<script setup>
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'
import { abortSession, createSession, recordTable } from '@/api/client'
import { formatSeconds, generateShuffledGrid } from '@/utils/format'

const emit = defineEmits(['session-finished'])
let disposed = false

const stage = ref('intro') // 'intro' | 'active'
const session = ref(null)

const isStarting = ref(false)
const startError = ref('')

const currentTableNumber = ref(1)
const gridNumbers = ref([])
const nextExpected = ref(1)
const errorsCount = ref(0)
const hasClickedInCurrentTable = ref(false)

const elapsedMs = ref(0)
let tableStartMs = 0
let timerFrameId = null

const wrongCell = ref(null)
const correctCell = ref(null)
let wrongTimeoutId = null
let correctTimeoutId = null

const isSubmitting = ref(false)
const isAborting = ref(false)
const pendingAbort = ref(false)
const actionError = ref('')
const pendingTablePayload = ref(null)

const totalTables = computed(() => session.value?.conditions?.table_count ?? 5)
const showTimer = computed(() => session.value?.conditions?.show_timer !== false)

const canAbort = computed(
  () =>
    stage.value === 'active' &&
    !isSubmitting.value &&
    !isAborting.value &&
    !pendingTablePayload.value &&
    (!hasClickedInCurrentTable.value || pendingAbort.value),
)

function stopTimer() {
  if (timerFrameId !== null) {
    cancelAnimationFrame(timerFrameId)
    timerFrameId = null
  }
}

function tickTimer() {
  elapsedMs.value = Math.max(0, performance.now() - tableStartMs)
  timerFrameId = requestAnimationFrame(tickTimer)
}

function startTimer() {
  stopTimer()
  tableStartMs = performance.now()
  elapsedMs.value = 0
  timerFrameId = requestAnimationFrame(tickTimer)
}

function setupTable(tableNumber) {
  currentTableNumber.value = tableNumber
  gridNumbers.value = generateShuffledGrid(25)
  nextExpected.value = 1
  errorsCount.value = 0
  hasClickedInCurrentTable.value = false
  wrongCell.value = null
  correctCell.value = null
  actionError.value = ''
  pendingTablePayload.value = null
  startTimer()
}

async function handleStartTest() {
  if (isStarting.value) return
  isStarting.value = true
  startError.value = ''

  try {
    const created = await createSession()
    if (disposed) return
    session.value = created
    stage.value = 'active'
    setupTable(1)
  } catch (err) {
    if (disposed) return
    startError.value = err?.message || 'Не удалось начать тестовый сеанс.'
  } finally {
    if (disposed) return
    isStarting.value = false
  }
}

function triggerWrongFlash(num) {
  if (wrongTimeoutId !== null) {
    clearTimeout(wrongTimeoutId)
    wrongTimeoutId = null
  }
  wrongCell.value = null
  nextTick(() => {
    if (disposed) return
    if (wrongTimeoutId !== null) {
      clearTimeout(wrongTimeoutId)
      wrongTimeoutId = null
    }
    wrongCell.value = num
    wrongTimeoutId = setTimeout(() => {
      wrongCell.value = null
      wrongTimeoutId = null
    }, 420)
  })
}

function triggerCorrectFlash(num) {
  if (correctTimeoutId !== null) {
    clearTimeout(correctTimeoutId)
    correctTimeoutId = null
  }
  correctCell.value = num
  correctTimeoutId = setTimeout(() => {
    correctCell.value = null
    correctTimeoutId = null
  }, 180)
}

async function submitCompletedTable(payload) {
  if (!session.value || isSubmitting.value) return
  isSubmitting.value = true
  actionError.value = ''

  try {
    const updated = await recordTable(session.value.session_code, payload)
    if (disposed) return
    session.value = updated
    pendingTablePayload.value = null

    if (updated.status === 'completed' || currentTableNumber.value >= totalTables.value) {
      stopTimer()
      emit('session-finished', updated)
      return
    }

    setupTable(currentTableNumber.value + 1)
  } catch (err) {
    if (disposed) return
    pendingTablePayload.value = payload
    actionError.value = err?.message || 'Не удалось сохранить измерение таблицы.'
  } finally {
    if (disposed) return
    isSubmitting.value = false
  }
}

function handleCellClick(num) {
  if (stage.value !== 'active' || isSubmitting.value || pendingAbort.value || pendingTablePayload.value) {
    return
  }

  hasClickedInCurrentTable.value = true

  if (num !== nextExpected.value) {
    errorsCount.value += 1
    triggerWrongFlash(num)
    return
  }

  triggerCorrectFlash(num)

  if (num < 25) {
    nextExpected.value += 1
    return
  }

  stopTimer()
  const durationMs = Math.max(0, Math.round(performance.now() - tableStartMs))
  elapsedMs.value = durationMs

  submitCompletedTable({
    table_number: currentTableNumber.value,
    duration_ms: durationMs,
    errors_count: errorsCount.value,
  })
}

async function handleRetrySubmitTable() {
  if (!pendingTablePayload.value) return
  await submitCompletedTable(pendingTablePayload.value)
}

async function handleAbortTest() {
  if (!canAbort.value || !session.value) return
  isAborting.value = true
  pendingAbort.value = true
  actionError.value = ''
  stopTimer()

  try {
    const aborted = await abortSession(session.value.session_code, currentTableNumber.value)
    if (disposed) return
    session.value = aborted
    emit('session-finished', aborted)
  } catch (err) {
    if (disposed) return
    actionError.value = err?.message || 'Не удалось прервать тестирование.'
  } finally {
    if (disposed) return
    isAborting.value = false
  }
}

onBeforeUnmount(() => {
  disposed = true
  stopTimer()
  if (wrongTimeoutId !== null) clearTimeout(wrongTimeoutId)
  if (correctTimeoutId !== null) clearTimeout(correctTimeoutId)
})
</script>

<template>
  <div class="runner-container">
    <!-- Экран введения -->
    <section v-if="stage === 'intro'" class="card intro-card" data-testid="test-intro">
      <div class="intro-header">
        <div>
          <span class="badge badge-neutral">Методика Шульте · Стандарт 5 × 5</span>
          <h2 class="intro-title">Проведение тестирования</h2>
        </div>
      </div>

      <p class="intro-lead">
        Методика предназначена для оценки темпа сенсомоторной реакции, устойчивости и
        распределения внимания при последовательном поиске чисел.
      </p>

      <div class="rules-box">
        <h3 class="rules-heading">Правила выполнения</h3>
        <ul class="rules-list">
          <li>
            Сеанс состоит из <strong>5 таблиц размером 5 × 5</strong> со случайно расположенными
            числами от <strong>1 до 25</strong>.
          </li>
          <li>
            В каждой таблице необходимо последовательно нажимать числа от <strong>1</strong> до
            <strong>25</strong> по возрастанию.
          </li>
          <li>
            Время выполнения измеряется отдельно для каждой таблицы. Ошибочное нажатие
            увеличивает счётчик ошибок, при этом таймер продолжает идти и ожидается то же число.
          </li>
          <li>
            <strong>Прерывание теста:</strong> прервать сеанс можно только после показа очередной
            таблицы <strong>до первого нажатия на любое число</strong> в ней. После первого нажатия
            кнопка прерывания блокируется до следующей таблицы.
          </li>
        </ul>
      </div>

      <div v-if="startError" class="alert alert-error" role="alert" data-testid="test-start-error">
        <span>{{ startError }}</span>
      </div>

      <div class="intro-actions">
        <button
          type="button"
          class="btn btn-primary btn-lg"
          data-testid="start-test-btn"
          :disabled="isStarting"
          @click="handleStartTest"
        >
          {{ isStarting ? 'Создание сеанса…' : 'Начать тестирование' }}
        </button>
      </div>
    </section>

    <!-- Активный экран сетки 5×5 -->
    <section v-else class="card active-card" data-testid="test-active">
      <div class="hud-bar">
        <div class="hud-metric">
          <span class="hud-label">Прогресс</span>
          <strong class="hud-value tabular-nums" data-testid="current-table">
            Таблица {{ currentTableNumber }} из {{ totalTables }}
          </strong>
        </div>

        <div class="hud-metric hud-target">
          <span class="hud-label">Ожидаемое число</span>
          <strong class="hud-value hud-target-num tabular-nums" data-testid="expected-number">
            {{ nextExpected }}
          </strong>
        </div>

        <div v-if="showTimer" class="hud-metric">
          <span class="hud-label">Время таблицы</span>
          <strong class="hud-value tabular-nums" data-testid="table-timer">
            {{ formatSeconds(elapsedMs) }}
          </strong>
        </div>

        <div class="hud-metric">
          <span class="hud-label">Ошибки</span>
          <strong
            class="hud-value tabular-nums"
            :class="{ 'text-danger': errorsCount > 0 }"
            data-testid="table-errors"
          >
            {{ errorsCount }}
          </strong>
        </div>
      </div>

      <div v-if="actionError" class="alert alert-error" role="alert" data-testid="test-action-error">
        <span>{{ actionError }}</span>
        <button
          v-if="pendingTablePayload"
          type="button"
          class="btn btn-secondary"
          :disabled="isSubmitting"
          @click="handleRetrySubmitTable"
        >
          {{ isSubmitting ? 'Отправка…' : 'Повторить отправку таблицы' }}
        </button>
      </div>

      <div class="grid-stage">
        <div
          class="schulte-grid"
          :class="{ 'grid-locked': isSubmitting || pendingAbort || Boolean(pendingTablePayload) }"
          role="group"
          aria-label="Таблица Шульте 5 на 5"
          data-testid="schulte-grid"
        >
          <button
            v-for="num in gridNumbers"
            :key="`${currentTableNumber}-${num}`"
            type="button"
            class="schulte-cell tabular-nums"
            :class="{
              'is-wrong': wrongCell === num,
              'is-correct': correctCell === num,
            }"
            :data-testid="`cell-${num}`"
            :disabled="isSubmitting || pendingAbort || Boolean(pendingTablePayload)"
            @click="handleCellClick(num)"
          >
            {{ num }}
          </button>
        </div>
      </div>

      <div class="runner-footer">
        <div class="abort-group">
          <button
            type="button"
            class="btn btn-danger-outline"
            data-testid="abort-test-btn"
            :disabled="!canAbort"
            @click="handleAbortTest"
          >
            {{ isAborting ? 'Прерывание…' : pendingAbort ? 'Повторить прерывание' : 'Прервать тест' }}
          </button>

          <p
            v-if="hasClickedInCurrentTable"
            class="abort-hint abort-hint-locked"
            data-testid="abort-hint"
          >
            Прерывание доступно только до первого нажатия на число в текущей таблице
          </p>
          <p v-else class="abort-hint" data-testid="abort-hint-ready">
            Сеанс можно прервать до первого нажатия на число в текущей таблице.
          </p>
        </div>

        <span v-if="session?.session_code" class="session-code-chip mono">
          {{ session.session_code }}
        </span>
      </div>
    </section>
  </div>
</template>

<style scoped>
.runner-container {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.intro-card {
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
}

.intro-title {
  margin: 0.6rem 0 0;
  font-size: 1.45rem;
  font-weight: 700;
}

.intro-lead {
  margin: 0;
  color: var(--text-secondary);
  font-size: 1rem;
  max-width: 68ch;
}

.rules-box {
  background-color: var(--bg-page);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 1.125rem 1.25rem;
}

.rules-heading {
  margin: 0 0 0.625rem;
  font-size: 1rem;
  font-weight: 700;
}

.rules-list {
  margin: 0;
  padding-left: 1.25rem;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  color: var(--text-secondary);
  font-size: 0.95rem;
}

.intro-actions {
  display: flex;
  align-items: center;
  gap: 1rem;
}

.btn-lg {
  padding: 0.78rem 1.5rem;
  font-size: 1rem;
}

.active-card {
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
}

.hud-bar {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(145px, 1fr));
  gap: 0.75rem;
}

.hud-metric {
  background-color: var(--bg-page);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 0.75rem 0.9rem;
  display: flex;
  flex-direction: column;
  gap: 0.2rem;
}

.hud-target {
  background-color: var(--bg-accent-soft);
  border-color: #b7dcd7;
}

.hud-label {
  font-size: 0.78rem;
  color: var(--text-muted);
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

.hud-value {
  font-size: 1.15rem;
  color: var(--text-primary);
}

.hud-target-num {
  font-size: 1.45rem;
  color: var(--accent);
}

.text-danger {
  color: var(--danger);
}

.grid-stage {
  display: flex;
  justify-content: center;
  padding: 0.25rem 0;
}

.schulte-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 0.625rem;
  width: 100%;
  max-width: 470px;
}

.grid-locked {
  opacity: 0.72;
}

.schulte-cell {
  aspect-ratio: 1 / 1;
  display: flex;
  align-items: center;
  justify-content: center;
  background-color: var(--bg-surface);
  border: 2px solid var(--border-strong);
  border-radius: var(--radius-md);
  font-size: clamp(1.35rem, 3.8vw, 1.95rem);
  font-weight: 700;
  color: var(--text-primary);
  cursor: pointer;
  user-select: none;
  transition:
    background-color 0.12s ease,
    border-color 0.12s ease,
    transform 0.08s ease;
}

.schulte-cell:hover:not(:disabled) {
  background-color: var(--bg-page);
  border-color: var(--accent);
}

.schulte-cell:active:not(:disabled) {
  transform: scale(0.97);
}

.schulte-cell:focus-visible {
  outline: 3px solid var(--accent-ring);
  outline-offset: 2px;
}

.schulte-cell.is-correct {
  background-color: var(--bg-success-soft);
  border-color: var(--success);
  color: var(--success);
}

.schulte-cell.is-wrong {
  background-color: var(--bg-danger-soft);
  border-color: var(--danger);
  color: var(--danger);
  animation: cell-shake 0.36s ease;
}

@keyframes cell-shake {
  0%,
  100% {
    transform: translateX(0);
  }
  20% {
    transform: translateX(-5px);
  }
  40% {
    transform: translateX(5px);
  }
  60% {
    transform: translateX(-4px);
  }
  80% {
    transform: translateX(4px);
  }
}

.runner-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  padding-top: 0.75rem;
  border-top: 1px solid var(--border-subtle);
}

.abort-group {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.75rem;
}

.abort-hint {
  margin: 0;
  font-size: 0.875rem;
  color: var(--text-muted);
}

.abort-hint-locked {
  color: var(--warning);
  font-weight: 500;
}

.session-code-chip {
  font-size: 0.82rem;
  color: var(--text-muted);
  background-color: var(--bg-page);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 0.25rem 0.55rem;
}

@media (max-width: 500px) {
  .schulte-grid {
    gap: 0.42rem;
  }

  .schulte-cell {
    border-radius: var(--radius-sm);
  }
}
</style>
