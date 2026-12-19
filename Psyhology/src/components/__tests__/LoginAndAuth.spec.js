import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '@/App.vue'
import * as apiClient from '@/api/client'

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    getMe: vi.fn(),
    login: vi.fn(),
    logout: vi.fn(),
    setUnauthorizedHandler: vi.fn(),
    createSession: vi.fn(),
    getProtocols: vi.fn(),
    recordTable: vi.fn(),
    abortSession: vi.fn(),
  }
})

const PATIENT_AUTH = {
  user: {
    id: 2,
    username: 'ivanov',
    role: 'patient',
    display_name: 'Иванов И.И.',
  },
  subject: {
    id: 2,
    subject_code: 'SUBJ-ivanov',
    display_name: 'Иванов И.И.',
    is_demo: false,
    is_archived: false,
  },
}

describe('Login and auth lifecycle in App', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    apiClient.logout.mockResolvedValue({ status: 'ok' })
    apiClient.getProtocols.mockResolvedValue({
      subject: PATIENT_AUTH.subject,
      total: 0,
      limit: 50,
      offset: 0,
      items: [],
    })
  })

  it('shows login view and hides navigation when unauthenticated (401)', async () => {
    apiClient.getMe.mockRejectedValue(
      new apiClient.ApiError('Требуется вход в систему.', {
        status: 401,
        code: 'UNAUTHENTICATED',
      }),
    )

    const wrapper = mount(App)
    await flushPromises()

    expect(wrapper.find('[data-testid="login-view"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="nav-test"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="logout-btn"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('shows error on failed login and transitions to patient workspace on success, then logs out', async () => {
    apiClient.getMe.mockRejectedValue(
      new apiClient.ApiError('Требуется вход в систему.', {
        status: 401,
        code: 'UNAUTHENTICATED',
      }),
    )
    apiClient.login
      .mockRejectedValueOnce(
        new apiClient.ApiError('Неверный логин или пароль.', {
          status: 401,
          code: 'INVALID_CREDENTIALS',
        }),
      )
      .mockResolvedValueOnce(PATIENT_AUTH)

    const wrapper = mount(App)
    await flushPromises()

    await wrapper.get('[data-testid="login-username"]').setValue('ivanov')
    await wrapper.get('[data-testid="login-password"]').setValue('wrongpass')
    expect(wrapper.get('[data-testid="login-submit-btn"]').element.tagName).toBe('BUTTON')
    await wrapper.get('[data-testid="login-form"]').trigger('submit')
    await flushPromises()

    expect(wrapper.get('[data-testid="login-error"]').text()).toContain('Неверный логин или пароль.')

    await wrapper.get('[data-testid="login-password"]').setValue('GoodPass1')
    await wrapper.get('[data-testid="login-form"]').trigger('submit')
    await flushPromises()

    expect(apiClient.login).toHaveBeenLastCalledWith('ivanov', 'GoodPass1')
    expect(wrapper.find('[data-testid="login-view"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="user-badge"]').text()).toContain('Иванов И.И.')
    expect(wrapper.find('[data-testid="test-intro"]').exists()).toBe(true)

    await wrapper.get('[data-testid="logout-btn"]').trigger('click')
    await flushPromises()

    expect(apiClient.logout).toHaveBeenCalledTimes(1)
    expect(wrapper.find('[data-testid="login-view"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('reports a failed server logout and allows retrying', async () => {
    apiClient.getMe.mockResolvedValue(PATIENT_AUTH)
    apiClient.logout.mockRejectedValueOnce(new Error('Сеть недоступна'))
    const wrapper = mount(App)
    await flushPromises()
    await wrapper.get('[data-testid="logout-btn"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="logout-error"]').text()).toContain('Сеть недоступна')
    await wrapper.get('[data-testid="logout-btn"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="login-view"]').exists()).toBe(true)
    wrapper.unmount()
  })
})
