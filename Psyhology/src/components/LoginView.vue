<script setup>
import { ref } from 'vue'
import { login } from '@/api/client'

const emit = defineEmits(['logged-in'])

const username = ref('')
const password = ref('')
const isSubmitting = ref(false)
const errorMessage = ref('')

async function handleSubmit() {
  if (isSubmitting.value) return
  if (!username.value.trim() || !password.value) {
    errorMessage.value = 'Введите логин и пароль.'
    return
  }

  isSubmitting.value = true
  errorMessage.value = ''

  try {
    const authPayload = await login(username.value, password.value)
    emit('logged-in', authPayload)
  } catch (err) {
    errorMessage.value = err?.message || 'Не удалось выполнить вход.'
  } finally {
    isSubmitting.value = false
  }
}
</script>

<template>
  <section class="card login-card" data-testid="login-view">
    <div class="login-header">
      <span class="badge badge-neutral">Методика Шульте</span>
      <h2 class="login-title">Вход в систему</h2>
      <p class="login-subtitle">
        Введите логин и пароль, выданные психологом, или войдите в кабинет администратора.
      </p>
    </div>

    <form class="login-form" data-testid="login-form" @submit.prevent="handleSubmit">
      <div class="field-group">
        <label class="field-label" for="login-username">Логин</label>
        <input
          id="login-username"
          v-model="username"
          type="text"
          autocomplete="username"
          class="text-input"
          placeholder="Например, ivanov"
          data-testid="login-username"
          :disabled="isSubmitting"
          required
        />
      </div>

      <div class="field-group">
        <label class="field-label" for="login-password">Пароль</label>
        <input
          id="login-password"
          v-model="password"
          type="password"
          autocomplete="current-password"
          class="text-input"
          placeholder="Введите пароль"
          data-testid="login-password"
          :disabled="isSubmitting"
          required
        />
      </div>

      <div v-if="errorMessage" class="alert alert-error" role="alert" data-testid="login-error">
        <span>{{ errorMessage }}</span>
      </div>

      <button
        type="submit"
        class="btn btn-primary login-btn"
        data-testid="login-submit-btn"
        :disabled="isSubmitting"
      >
        {{ isSubmitting ? 'Вход…' : 'Войти' }}
      </button>
    </form>
  </section>
</template>

<style scoped>
.login-card {
  max-width: 440px;
  width: 100%;
  margin: 2rem auto 0;
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
}

.login-header {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 0.45rem;
}

.login-title {
  margin: 0.15rem 0 0;
  font-size: 1.45rem;
  font-weight: 700;
}

.login-subtitle {
  margin: 0;
  font-size: 0.9375rem;
  color: var(--text-secondary);
}

.login-form {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.field-group {
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
}

.field-label {
  font-size: 0.875rem;
  font-weight: 600;
  color: var(--text-primary);
}

.text-input {
  width: 100%;
  padding: 0.65rem 0.85rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-sm);
  background-color: var(--bg-surface);
  color: var(--text-primary);
  font: inherit;
  font-size: 0.95rem;
}

.text-input:focus {
  outline: 3px solid var(--accent-ring);
  border-color: var(--accent);
}

.login-btn {
  width: 100%;
  padding: 0.72rem 1.25rem;
}
</style>
