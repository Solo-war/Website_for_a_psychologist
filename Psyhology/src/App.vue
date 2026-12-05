<script setup>
import { onMounted, ref } from 'vue'
import { getDemoSubject } from '@/api/client'
import HistoryView from '@/components/HistoryView.vue'
import ResultView from '@/components/ResultView.vue'
import TestRunner from '@/components/TestRunner.vue'

const activeTab = ref('test') // 'test' | 'history'
const demoSubject = ref(null)
const isLoadingSubject = ref(true)
const subjectError = ref('')

const completedSession = ref(null)
const runnerKey = ref(0)
const historyKey = ref(0)

async function loadDemoSubject() {
  isLoadingSubject.value = true
  subjectError.value = ''

  try {
    demoSubject.value = await getDemoSubject()
  } catch (err) {
    subjectError.value =
      err?.message || 'Не удалось получить данные демонстрационного испытуемого.'
  } finally {
    isLoadingSubject.value = false
  }
}

function handleSessionFinished(session) {
  completedSession.value = session
}

function handleSessionSaved() {
  if (completedSession.value) {
    completedSession.value = { ...completedSession.value, is_saved: true }
  }
}

function handleRestartTest() {
  completedSession.value = null
  runnerKey.value += 1
  activeTab.value = 'test'
}

function openHistory() {
  historyKey.value += 1
  activeTab.value = 'history'
}

function openTestTab() {
  activeTab.value = 'test'
}

onMounted(() => {
  loadDemoSubject()
})
</script>

<template>
  <div class="app-shell">
    <header class="topbar">
      <div class="topbar-inner">
        <div class="brand-block">
          <h1 class="app-title">Таблицы Шульте</h1>
          <div class="subject-pill" data-testid="subject-badge">
            <span class="subject-dot" :class="{ 'is-offline': Boolean(subjectError) }"></span>
            <span v-if="isLoadingSubject">Загрузка испытуемого…</span>
            <span v-else-if="demoSubject">{{ demoSubject.display_name }}</span>
            <span v-else>Демонстрационный испытуемый (нет связи)</span>
          </div>
        </div>

        <nav class="nav-tabs" aria-label="Основная навигация">
          <button
            type="button"
            class="nav-tab"
            :class="{ 'is-active': activeTab === 'test' }"
            data-testid="nav-test"
            @click="openTestTab"
          >
            Тестирование
          </button>
          <button
            type="button"
            class="nav-tab"
            :class="{ 'is-active': activeTab === 'history' }"
            data-testid="nav-history"
            @click="openHistory"
          >
            История тестирований
          </button>
        </nav>
      </div>
    </header>

    <main class="main-content">
      <div
        v-if="subjectError"
        class="alert alert-warning subject-banner"
        role="alert"
        data-testid="subject-error-banner"
      >
        <span>
          Сервер недоступен или вернул ошибку при загрузке испытуемого: {{ subjectError }}
        </span>
        <button
          type="button"
          class="btn btn-secondary"
          :disabled="isLoadingSubject"
          @click="loadDemoSubject"
        >
          Повторить
        </button>
      </div>

      <ResultView
        v-if="activeTab === 'test' && completedSession"
        :session="completedSession"
        @restart="handleRestartTest"
        @open-history="openHistory"
        @session-saved="handleSessionSaved"
      />

      <div v-if="!completedSession" v-show="activeTab === 'test'">
        <TestRunner
          :key="runnerKey"
          :subject="demoSubject"
          @session-finished="handleSessionFinished"
        />
      </div>

      <HistoryView
        v-if="activeTab === 'history'"
        :key="historyKey"
        :subject="demoSubject"
        @go-to-test="openTestTab"
      />
    </main>
  </div>
</template>

<style scoped>
.app-shell {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.topbar {
  background-color: var(--bg-surface);
  border-bottom: 1px solid var(--border-subtle);
  position: sticky;
  top: 0;
  z-index: 20;
}

.topbar-inner {
  max-width: 960px;
  margin: 0 auto;
  padding: 0.85rem 1.25rem;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.85rem 1.25rem;
}

.brand-block {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.75rem 1rem;
}

.app-title {
  margin: 0;
  font-size: 1.25rem;
  font-weight: 700;
  letter-spacing: -0.01em;
  color: var(--text-primary);
}

.subject-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  background-color: var(--bg-page);
  border: 1px solid var(--border-subtle);
  border-radius: 999px;
  padding: 0.25rem 0.7rem;
  font-size: 0.84rem;
  font-weight: 500;
  color: var(--text-secondary);
}

.subject-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background-color: var(--accent);
  flex-shrink: 0;
}

.subject-dot.is-offline {
  background-color: var(--warning);
}

.nav-tabs {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  background-color: var(--bg-page);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 0.25rem;
}

.nav-tab {
  border: none;
  background: transparent;
  padding: 0.48rem 0.9rem;
  border-radius: var(--radius-sm);
  font-size: 0.92rem;
  font-weight: 600;
  color: var(--text-secondary);
  cursor: pointer;
  transition:
    background-color 0.15s ease,
    color 0.15s ease;
}

.nav-tab:hover {
  color: var(--text-primary);
}

.nav-tab:focus-visible {
  outline: 3px solid var(--accent-ring);
  outline-offset: 1px;
}

.nav-tab.is-active {
  background-color: var(--bg-surface);
  color: var(--accent);
  box-shadow: 0 1px 3px rgba(23, 37, 47, 0.08);
}

.main-content {
  width: 100%;
  max-width: 960px;
  margin: 0 auto;
  padding: 1.5rem 1.25rem 2.5rem;
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
}

.subject-banner {
  margin-bottom: 0.25rem;
}

@media (max-width: 640px) {
  .topbar-inner {
    padding: 0.75rem 1rem;
  }

  .main-content {
    padding: 1rem 0.85rem 2rem;
  }

  .nav-tabs {
    width: 100%;
  }

  .nav-tab {
    flex: 1;
    text-align: center;
  }
}
</style>
