<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { getMe, logout, setUnauthorizedHandler } from '@/api/client'
import AdminAllResultsView from '@/components/AdminAllResultsView.vue'
import AdminPatientsView from '@/components/AdminPatientsView.vue'
import AdminResultsView from '@/components/AdminResultsView.vue'
import HelpView from '@/components/HelpView.vue'
import HistoryView from '@/components/HistoryView.vue'
import LoginView from '@/components/LoginView.vue'
import ResultView from '@/components/ResultView.vue'
import TestRunner from '@/components/TestRunner.vue'

const isCheckingAuth = ref(true)
const authError = ref('')
const authState = ref(null) // { user, subject } | null
const isLoggingOut = ref(false)
const logoutError = ref('')

const activeTab = ref('test') // 'test' | 'history' | 'help'
const completedSession = ref(null)
const runnerKey = ref(0)
const historyKey = ref(0)

const adminTab = ref('patients') // 'patients' | 'results' | 'all-results'
const selectedAdminSubjectCode = ref(null)

const currentUser = computed(() => authState.value?.user || null)
const currentSubject = computed(() => authState.value?.subject || null)
const isPatient = computed(() => currentUser.value?.role === 'patient')
const isAdmin = computed(() => currentUser.value?.role === 'admin')

function clearSessionState() {
  logoutError.value = ''
  authState.value = null
  completedSession.value = null
  activeTab.value = 'test'
  adminTab.value = 'patients'
  selectedAdminSubjectCode.value = null
  runnerKey.value += 1
}

async function checkAuth() {
  isCheckingAuth.value = true
  authError.value = ''

  try {
    authState.value = await getMe()
  } catch (err) {
    if (err?.status === 401) {
      clearSessionState()
    } else {
      authError.value = err?.message || 'Не удалось проверить состояние авторизации.'
    }
  } finally {
    isCheckingAuth.value = false
  }
}

function handleLoggedIn(payload) {
  authError.value = ''
  authState.value = payload
  completedSession.value = null
  activeTab.value = 'test'
  adminTab.value = 'patients'
  selectedAdminSubjectCode.value = null
  runnerKey.value += 1
  historyKey.value += 1
}

async function handleLogout() {
  if (isLoggingOut.value) return
  isLoggingOut.value = true
  logoutError.value = ''
  try {
    await logout()
    clearSessionState()
  } catch (err) {
    logoutError.value = err?.message || 'Не удалось завершить сеанс. Повторите выход.'
  } finally {
    isLoggingOut.value = false
  }
}

function handleSessionFinished(session) {
  completedSession.value = session
}

function handleSessionSaved(sessionCode) {
  if (completedSession.value?.session_code === sessionCode) {
    completedSession.value = { ...completedSession.value, is_saved: true }
    if (activeTab.value === 'history') historyKey.value += 1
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

function openHelpTab() {
  activeTab.value = 'help'
}

function openAdminPatientResults(subjectCode) {
  selectedAdminSubjectCode.value = subjectCode
  adminTab.value = 'results'
}

onMounted(() => {
  setUnauthorizedHandler(() => {
    if (!isLoggingOut.value) clearSessionState()
  })
  checkAuth()
})

onBeforeUnmount(() => {
  setUnauthorizedHandler(null)
})
</script>

<template>
  <div class="app-shell">
    <header class="topbar">
      <div class="topbar-inner">
        <div class="brand-block">
          <h1 class="app-title">Таблицы Шульте</h1>
          <div v-if="currentUser" class="subject-pill" data-testid="user-badge">
            <span class="subject-dot"></span>
            <span>{{ currentUser.display_name }}</span>
          </div>
        </div>

        <div v-if="currentUser" class="header-controls">
          <nav v-if="isPatient" class="nav-tabs" aria-label="Навигация пациента">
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
            <button
              type="button"
              class="nav-tab"
              :class="{ 'is-active': activeTab === 'help' }"
              data-testid="nav-help"
              @click="openHelpTab"
            >
              Справка
            </button>
          </nav>

          <nav v-else-if="isAdmin" class="nav-tabs" aria-label="Навигация психолога">
            <button
              type="button"
              class="nav-tab"
              :class="{ 'is-active': adminTab === 'patients' }"
              data-testid="admin-nav-patients"
              @click="adminTab = 'patients'"
            >
              Пациенты
            </button>
            <button
              type="button"
              class="nav-tab"
              :class="{ 'is-active': adminTab === 'results' }"
              data-testid="admin-nav-results"
              @click="adminTab = 'results'"
            >
              Результаты пациентов
            </button>
            <button
              type="button"
              class="nav-tab"
              :class="{ 'is-active': adminTab === 'all-results' }"
              data-testid="admin-nav-all-results"
              @click="adminTab = 'all-results'"
            >
              Все результаты
            </button>
          </nav>

          <button
            type="button"
            class="btn btn-secondary btn-logout"
            data-testid="logout-btn"
            :disabled="isLoggingOut"
            @click="handleLogout"
          >
            {{ isLoggingOut ? 'Выход…' : 'Выйти' }}
          </button>
        </div>
      </div>
    </header>

    <main class="main-content">
      <div v-if="logoutError && currentUser" class="alert alert-error" role="alert" data-testid="logout-error">
        {{ logoutError }}
      </div>
      <section v-if="isCheckingAuth" class="card auth-loading" data-testid="auth-loading">
        Проверка сеанса…
      </section>

      <div
        v-else-if="authError && !currentUser"
        class="alert alert-warning"
        role="alert"
        data-testid="auth-error-banner"
      >
        <span>{{ authError }}</span>
        <button type="button" class="btn btn-secondary" @click="checkAuth">
          Повторить
        </button>
      </div>

      <LoginView v-else-if="!currentUser" @logged-in="handleLoggedIn" />

      <template v-else-if="isPatient">
        <ResultView
          v-if="completedSession"
          v-show="activeTab === 'test'"
          :key="completedSession.session_code"
          :session="completedSession"
          @restart="handleRestartTest"
          @open-history="openHistory"
          @session-saved="handleSessionSaved"
        />

        <div v-if="!completedSession" v-show="activeTab === 'test'">
          <TestRunner
            :key="runnerKey"
            @session-finished="handleSessionFinished"
          />
        </div>

        <HistoryView
          v-if="activeTab === 'history'"
          :key="historyKey"
          :subject="currentSubject"
          @go-to-test="openTestTab"
        />

        <HelpView
          v-if="activeTab === 'help'"
          @go-to-test="openTestTab"
        />
      </template>

      <template v-else-if="isAdmin">
        <AdminPatientsView
          v-show="adminTab === 'patients'"
          :active="adminTab === 'patients'"
          @open-results="openAdminPatientResults"
        />
        <AdminAllResultsView v-if="adminTab === 'all-results'" />
        <AdminResultsView
          v-else-if="adminTab === 'results'"
          :initial-subject-code="selectedAdminSubjectCode"
        />
      </template>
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
  max-width: 1040px;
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

.header-controls {
  display: flex;
  flex: 1 1 auto;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.65rem;
}

.nav-tabs {
  display: flex;
  flex-wrap: wrap;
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

.btn-logout {
  margin-left: auto;
  padding: 0.46rem 0.9rem;
  font-size: 0.875rem;
}

.main-content {
  width: 100%;
  max-width: 1040px;
  margin: 0 auto;
  padding: 1.5rem 1.25rem 2.5rem;
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
}

.auth-loading {
  text-align: center;
  color: var(--text-secondary);
  padding: 2rem;
}

@media (max-width: 640px) {
  .topbar-inner {
    padding: 0.75rem 1rem;
  }

  .main-content {
    padding: 1rem 0.85rem 2rem;
  }

  .header-controls {
    width: 100%;
  }

  .nav-tabs {
    flex: 1;
  }

  .nav-tab {
    flex: 1;
    text-align: center;
  }
}
</style>
