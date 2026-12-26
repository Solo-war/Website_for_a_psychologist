<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  createAdminPatient,
  listAdminPatients,
  resetAdminPatientPassword,
  setAdminPatientArchived,
  updateAdminPatient,
} from '@/api/client'
import { formatDateTime } from '@/utils/format'

const props = defineProps({
  active: { type: Boolean, default: true },
})
const emit = defineEmits(['open-results'])

const PASSWORD_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789'

function generateReadablePassword(length = 10) {
  if (typeof globalThis.crypto?.getRandomValues !== 'function') {
    throw new Error(
      'Генерация пароля недоступна: браузер не поддерживает криптографически стойкий генератор случайных чисел.',
    )
  }
  const bytes = new Uint8Array(length)
  globalThis.crypto.getRandomValues(bytes)
  return Array.from(bytes, (b) => PASSWORD_ALPHABET[b % PASSWORD_ALPHABET.length]).join('')
}

const patients = ref([])
const isLoading = ref(false)
const listError = ref('')
const searchQuery = ref('')
const includeArchived = ref(true)
let listRequestId = 0
let searchDebounceId = null

function clearSearchDebounce() {
  if (searchDebounceId !== null) {
    clearTimeout(searchDebounceId)
    searchDebounceId = null
  }
}

function handleSearchInput() {
  clearSearchDebounce()
  searchDebounceId = setTimeout(() => {
    searchDebounceId = null
    loadPatients()
  }, 250)
}

const showCreateForm = ref(false)
const createDisplayName = ref('')
const createUsername = ref('')
const createPassword = ref('')
const isCreating = ref(false)
const createError = ref('')

const issuedCredentials = ref(null) // { title, displayName, username, password }
const copyFeedback = ref('')

const editingCode = ref('')
const editDisplayName = ref('')
const editUsername = ref('')
const isUpdating = ref(false)
const editError = ref('')

const resettingCode = ref('')
const resetPasswordValue = ref('')
const isResetting = ref(false)
const resetError = ref('')

const archivingCode = ref('')
const actionError = ref('')
const isMutating = computed(() =>
  isCreating.value || isUpdating.value || isResetting.value || Boolean(archivingCode.value),
)

async function loadPatients() {
  clearSearchDebounce()
  const requestId = ++listRequestId
  isLoading.value = true
  listError.value = ''

  try {
    const res = await listAdminPatients({
      includeArchived: includeArchived.value,
      search: searchQuery.value,
    })
    if (requestId === listRequestId) patients.value = Array.isArray(res?.items) ? res.items : []
  } catch (err) {
    if (requestId === listRequestId) {
      listError.value = err?.message || 'Не удалось загрузить список пациентов.'
    }
  } finally {
    if (requestId === listRequestId) isLoading.value = false
  }
}

function toggleCreateForm() {
  if (isMutating.value) return
  showCreateForm.value = !showCreateForm.value
  createError.value = ''
  actionError.value = ''
}

function fillGeneratedCreatePassword() {
  createError.value = ''
  try {
    createPassword.value = generateReadablePassword(10)
  } catch (err) {
    createError.value = err?.message || 'Не удалось сгенерировать пароль.'
  }
}

function fillGeneratedResetPassword() {
  resetError.value = ''
  try {
    resetPasswordValue.value = generateReadablePassword(10)
  } catch (err) {
    resetError.value = err?.message || 'Не удалось сгенерировать пароль.'
  }
}

async function copyCredentials() {
  if (!issuedCredentials.value) return
  const text = `Логин: ${issuedCredentials.value.username}\nПароль: ${issuedCredentials.value.password}`
  copyFeedback.value = ''
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      copyFeedback.value = 'Скопировано в буфер обмена.'
    } else {
      copyFeedback.value = 'Скопируйте логин и пароль вручную.'
    }
  } catch {
    copyFeedback.value = 'Не удалось скопировать автоматически — скопируйте вручную.'
  }
}

async function handleCreatePatient() {
  if (isMutating.value) return
  isCreating.value = true
  createError.value = ''
  copyFeedback.value = ''

  try {
    const plainPassword = createPassword.value
    const created = await createAdminPatient({
      display_name: createDisplayName.value,
      username: createUsername.value,
      password: plainPassword,
    })
    issuedCredentials.value = {
      title: 'Пациент создан',
      displayName: created.display_name,
      username: created.username,
      password: plainPassword,
    }
    createDisplayName.value = ''
    createUsername.value = ''
    createPassword.value = ''
    showCreateForm.value = false
    await loadPatients()
  } catch (err) {
    createError.value = err?.message || 'Не удалось создать учётную запись пациента.'
  } finally {
    isCreating.value = false
  }
}

function startEdit(patient) {
  if (isMutating.value) return
  resettingCode.value = ''
  resetError.value = ''
  actionError.value = ''
  editingCode.value = patient.subject_code
  editDisplayName.value = patient.display_name
  editUsername.value = patient.username || ''
  editError.value = ''
}

function cancelEdit() {
  if (isMutating.value) return
  editingCode.value = ''
  editError.value = ''
}

async function handleUpdatePatient(patient) {
  if (isMutating.value) return
  isUpdating.value = true
  editError.value = ''

  try {
    const payload = {
      display_name: editDisplayName.value,
    }
    if (patient.username != null) {
      payload.username = editUsername.value
    }
    await updateAdminPatient(patient.subject_code, payload)
    editingCode.value = ''
    await loadPatients()
  } catch (err) {
    editError.value = err?.message || 'Не удалось обновить данные пациента.'
  } finally {
    isUpdating.value = false
  }
}

function startResetPassword(patient) {
  if (isMutating.value) return
  editingCode.value = ''
  editError.value = ''
  actionError.value = ''
  resettingCode.value = patient.subject_code
  resetPasswordValue.value = ''
  resetError.value = ''
}

function cancelResetPassword() {
  if (isMutating.value) return
  resettingCode.value = ''
  resetPasswordValue.value = ''
  resetError.value = ''
}

async function handleResetPassword(patient) {
  if (isMutating.value) return
  isResetting.value = true
  resetError.value = ''
  copyFeedback.value = ''

  try {
    const newPassword = resetPasswordValue.value
    await resetAdminPatientPassword(patient.subject_code, newPassword)
    issuedCredentials.value = {
      title: 'Пароль обновлён (прежние сессии сброшены)',
      displayName: patient.display_name,
      username: patient.username,
      password: newPassword,
    }
    resettingCode.value = ''
    resetPasswordValue.value = ''
  } catch (err) {
    resetError.value = err?.message || 'Не удалось изменить пароль.'
  } finally {
    isResetting.value = false
  }
}

async function handleToggleArchive(patient) {
  if (isMutating.value) return
  archivingCode.value = patient.subject_code
  actionError.value = ''

  try {
    await setAdminPatientArchived(patient.subject_code, !patient.is_archived)
    await loadPatients()
  } catch (err) {
    actionError.value = err?.message || 'Не удалось изменить статус архивации.'
  } finally {
    archivingCode.value = ''
  }
}

onMounted(() => {
  loadPatients()
})

onBeforeUnmount(() => {
  clearSearchDebounce()
})

watch(() => props.active, (active) => {
  if (active) loadPatients()
})
</script>

<template>
  <div class="admin-stack" data-testid="admin-patients-view">
    <section class="card panel-card">
      <div class="panel-header">
        <div>
          <h2 class="panel-title">Управление пациентами</h2>
          <p class="panel-subtitle">
            Создавайте учётные записи, выдавайте логины и пароли, перевыпускайте доступ или архивируйте записи.
          </p>
        </div>

        <button
          type="button"
          class="btn btn-primary"
          data-testid="create-patient-toggle-btn"
          :disabled="isMutating"
          @click="toggleCreateForm"
        >
          {{ showCreateForm ? 'Скрыть форму' : '+ Создать пациента' }}
        </button>
      </div>

      <!-- Карточка выданных учётных данных -->
      <div
        v-if="issuedCredentials"
        class="credentials-card"
        role="status"
        data-testid="created-credentials-card"
      >
        <div class="credentials-header">
          <div>
            <strong>{{ issuedCredentials.title }}: {{ issuedCredentials.displayName }}</strong>
            <p class="credentials-note">
              Передайте эти данные пациенту. После закрытия карточки пароль нельзя посмотреть повторно.
            </p>
          </div>
          <div class="credentials-actions">
            <button
              type="button"
              class="btn btn-secondary btn-sm"
              data-testid="copy-credentials-btn"
              @click="copyCredentials"
            >
              Скопировать логин и пароль
            </button>
            <button
              type="button"
              class="btn btn-secondary btn-sm"
              @click="issuedCredentials = null"
            >
              Закрыть
            </button>
          </div>
        </div>
        <div class="credentials-values mono">
          <span>Логин: <strong>{{ issuedCredentials.username }}</strong></span>
          <span>Пароль: <strong>{{ issuedCredentials.password }}</strong></span>
        </div>
        <p v-if="copyFeedback" class="copy-feedback">{{ copyFeedback }}</p>
      </div>

      <!-- Форма создания пациента -->
      <form
        v-if="showCreateForm"
        class="subpanel-form"
        data-testid="create-patient-form"
        @submit.prevent="handleCreatePatient"
      >
        <h3 class="subpanel-title">Новый пациент</h3>

        <div class="form-grid">
          <div class="field-group">
            <label class="field-label" for="create-display-name">Имя или метка пациента</label>
            <input
              id="create-display-name"
              v-model="createDisplayName"
              type="text"
              class="text-input"
              placeholder="Например, Иванов И.И."
              data-testid="create-display-name"
              :disabled="isMutating"
              required
            />
          </div>

          <div class="field-group">
            <label class="field-label" for="create-username">Логин (латиница, цифры, . _ -)</label>
            <input
              id="create-username"
              v-model="createUsername"
              type="text"
              class="text-input"
              placeholder="Например, ivanov"
              data-testid="create-username"
              :disabled="isMutating"
              required
            />
          </div>

          <div class="field-group field-password">
            <label class="field-label" for="create-password">Пароль (от 6 символов)</label>
            <div class="password-row">
              <input
                id="create-password"
                v-model="createPassword"
                type="text"
                class="text-input mono"
                placeholder="Минимум 6 символов"
                data-testid="create-password"
                :disabled="isMutating"
                required
              />
              <button
                type="button"
                class="btn btn-secondary btn-sm"
                data-testid="generate-password-btn"
                :disabled="isMutating"
                @click="fillGeneratedCreatePassword"
              >
                Сгенерировать
              </button>
            </div>
          </div>
        </div>

        <div v-if="createError" class="alert alert-error" role="alert" data-testid="create-patient-error">
          <span>{{ createError }}</span>
        </div>

        <div class="form-actions">
          <button
            type="submit"
            class="btn btn-primary"
            data-testid="create-patient-submit-btn"
            :disabled="isMutating"
          >
            {{ isCreating ? 'Сохранение…' : 'Создать учётную запись' }}
          </button>
        </div>
      </form>

      <!-- Фильтры -->
      <div class="toolbar">
        <input
          v-model="searchQuery"
          type="search"
          class="text-input search-input"
          placeholder="Поиск по имени, логину или коду…"
          data-testid="patients-search-input"
          @input="handleSearchInput"
        />
        <label class="checkbox-label">
          <input
            v-model="includeArchived"
            type="checkbox"
            data-testid="include-archived-checkbox"
            @change="loadPatients"
          />
          <span>Показывать архивных</span>
        </label>
        <button
          type="button"
          class="btn btn-secondary btn-sm"
          :disabled="isLoading"
          @click="loadPatients"
        >
          Обновить
        </button>
      </div>

      <div v-if="actionError" class="alert alert-error" role="alert">
        <span>{{ actionError }}</span>
      </div>

      <div v-if="isLoading" class="state-box">Загрузка списка пациентов…</div>

      <div v-else-if="listError" class="alert alert-error" role="alert">
        <span>{{ listError }}</span>
        <button type="button" class="btn btn-secondary btn-sm" @click="loadPatients">
          Повторить
        </button>
      </div>

      <div v-else-if="patients.length === 0" class="state-box" data-testid="patients-empty">
        Пациенты не найдены. Нажмите «+ Создать пациента», чтобы выдать первый логин и пароль.
      </div>

      <div v-else class="patients-list" data-testid="patients-list">
        <article
          v-for="patient in patients"
          :key="patient.subject_code"
          class="patient-card"
          :class="{ 'is-archived': patient.is_archived }"
          :data-testid="`patient-row-${patient.subject_code}`"
        >
          <div class="patient-main">
            <div class="patient-top">
              <strong class="patient-name">{{ patient.display_name }}</strong>
              <span
                class="badge"
                :class="patient.is_archived ? 'badge-aborted' : 'badge-completed'"
              >
                {{ patient.is_archived ? 'Архивирован' : 'Активен' }}
              </span>
            </div>

            <div class="patient-meta">
              <span>
                Логин:
                <code v-if="patient.username" class="mono">{{ patient.username }}</code>
                <em v-else>без учётной записи</em>
              </span>
              <span class="mono">{{ patient.subject_code }}</span>
              <span>Протоколов: <strong>{{ patient.saved_protocols_count }}</strong></span>
              <span class="tabular-nums">Создан: {{ formatDateTime(patient.created_at) }}</span>
            </div>
          </div>

          <div class="patient-actions">
            <button
              type="button"
              class="btn btn-primary btn-sm"
              :data-testid="`open-patient-results-btn-${patient.subject_code}`"
              @click="emit('open-results', patient.subject_code)"
            >
              Результаты
            </button>
            <button
              type="button"
              class="btn btn-secondary btn-sm"
              :data-testid="`edit-patient-btn-${patient.subject_code}`"
              :disabled="isMutating"
              @click="startEdit(patient)"
            >
              Изменить
            </button>
            <button
              v-if="patient.username != null"
              type="button"
              class="btn btn-secondary btn-sm"
              :data-testid="`reset-password-btn-${patient.subject_code}`"
              :disabled="isMutating"
              @click="startResetPassword(patient)"
            >
              Сменить пароль
            </button>
            <button
              v-if="patient.username != null"
              type="button"
              class="btn btn-sm"
              :class="patient.is_archived ? 'btn-secondary' : 'btn-danger-outline'"
              :data-testid="`archive-patient-btn-${patient.subject_code}`"
              :disabled="isMutating"
              @click="handleToggleArchive(patient)"
            >
              {{ patient.is_archived ? 'Восстановить' : 'Архивировать' }}
            </button>
          </div>

          <!-- Встроенная форма редактирования -->
          <form
            v-if="editingCode === patient.subject_code"
            class="inline-form"
            data-testid="edit-patient-form"
            @submit.prevent="handleUpdatePatient(patient)"
          >
            <div class="inline-grid">
              <div class="field-group">
                <label class="field-label">Имя / метка</label>
                <input
                  v-model="editDisplayName"
                  type="text"
                  class="text-input"
                  data-testid="edit-display-name-input"
                  :disabled="isMutating"
                  required
                />
              </div>
              <div v-if="patient.username != null" class="field-group">
                <label class="field-label">Логин</label>
                <input
                  v-model="editUsername"
                  type="text"
                  class="text-input"
                  data-testid="edit-username-input"
                  :disabled="isMutating"
                  required
                />
              </div>
            </div>
            <div v-if="editError" class="alert alert-error" role="alert">
              <span>{{ editError }}</span>
            </div>
            <div class="inline-actions">
              <button type="submit" class="btn btn-primary btn-sm" :disabled="isMutating">
                {{ isUpdating ? 'Сохранение…' : 'Сохранить' }}
              </button>
              <button type="button" class="btn btn-secondary btn-sm" :disabled="isMutating" @click="cancelEdit">
                Отмена
              </button>
            </div>
          </form>

          <!-- Встроенная форма сброса пароля -->
          <form
            v-if="resettingCode === patient.subject_code"
            class="inline-form"
            data-testid="reset-password-form"
            @submit.prevent="handleResetPassword(patient)"
          >
            <div class="field-group">
              <label class="field-label">Новый пароль для {{ patient.username }}</label>
              <div class="password-row">
                <input
                  v-model="resetPasswordValue"
                  type="text"
                  class="text-input mono"
                  placeholder="Минимум 6 символов"
                  data-testid="reset-password-input"
                  :disabled="isMutating"
                  required
                />
                <button
                  type="button"
                  class="btn btn-secondary btn-sm"
                  :disabled="isMutating"
                  @click="fillGeneratedResetPassword"
                >
                  Сгенерировать
                </button>
              </div>
            </div>
            <div v-if="resetError" class="alert alert-error" role="alert">
              <span>{{ resetError }}</span>
            </div>
            <div class="inline-actions">
              <button type="submit" class="btn btn-primary btn-sm" :disabled="isMutating">
                {{ isResetting ? 'Обновление…' : 'Установить пароль' }}
              </button>
              <button type="button" class="btn btn-secondary btn-sm" :disabled="isMutating" @click="cancelResetPassword">
                Отмена
              </button>
            </div>
          </form>
        </article>
      </div>
    </section>
  </div>
</template>

<style scoped>
.admin-stack {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.panel-card {
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
}

.panel-header {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 1rem;
  padding-bottom: 1rem;
  border-bottom: 1px solid var(--border-subtle);
}

.panel-title {
  margin: 0;
  font-size: 1.4rem;
  font-weight: 700;
}

.panel-subtitle {
  margin: 0.35rem 0 0;
  color: var(--text-secondary);
  font-size: 0.9375rem;
}

.credentials-card {
  background-color: var(--bg-success-soft);
  border: 1px solid var(--success-border);
  border-radius: var(--radius-md);
  padding: 1rem 1.125rem;
  display: flex;
  flex-direction: column;
  gap: 0.65rem;
}

.credentials-header {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 0.75rem;
}

.credentials-note {
  margin: 0.2rem 0 0;
  font-size: 0.85rem;
  color: var(--text-secondary);
}

.credentials-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  gap: 0.5rem;
}

.credentials-values {
  display: flex;
  flex-wrap: wrap;
  gap: 1.25rem;
  font-size: 0.95rem;
  background-color: rgba(255, 255, 255, 0.75);
  padding: 0.6rem 0.85rem;
  border-radius: var(--radius-sm);
}

.copy-feedback {
  margin: 0;
  font-size: 0.85rem;
  color: var(--success);
  font-weight: 600;
}

.subpanel-form {
  background-color: var(--bg-page);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 1.125rem;
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.subpanel-title {
  margin: 0;
  font-size: 1.05rem;
}

.form-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 0.9rem;
}

.field-group {
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
}

.field-label {
  font-size: 0.84rem;
  font-weight: 600;
  color: var(--text-secondary);
}

.text-input {
  width: 100%;
  padding: 0.55rem 0.75rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-sm);
  background-color: var(--bg-surface);
  color: var(--text-primary);
  font: inherit;
  font-size: 0.92rem;
}

.text-input:focus {
  outline: 3px solid var(--accent-ring);
  border-color: var(--accent);
}

.password-row {
  display: flex;
  gap: 0.5rem;
  align-items: center;
}

.form-actions {
  display: flex;
  justify-content: flex-start;
}

.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.75rem;
}

.search-input {
  flex: 1 1 240px;
}

.checkbox-label {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  font-size: 0.9rem;
  color: var(--text-secondary);
  cursor: pointer;
}

.state-box {
  background-color: var(--bg-page);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 1.75rem 1.25rem;
  text-align: center;
  color: var(--text-secondary);
}

.patients-list {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.patient-card {
  background-color: var(--bg-page);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 1rem 1.125rem;
  display: flex;
  flex-direction: column;
  gap: 0.85rem;
}

.patient-card.is-archived {
  opacity: 0.82;
}

.patient-main {
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
}

.patient-top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.6rem;
}

.patient-name {
  font-size: 1.05rem;
}

.patient-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem 1.1rem;
  font-size: 0.85rem;
  color: var(--text-secondary);
}

.patient-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.inline-form {
  background-color: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 0.85rem;
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.inline-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 0.75rem;
}

.inline-actions {
  display: flex;
  gap: 0.5rem;
}

.btn-sm {
  padding: 0.42rem 0.82rem;
  font-size: 0.875rem;
}
</style>
