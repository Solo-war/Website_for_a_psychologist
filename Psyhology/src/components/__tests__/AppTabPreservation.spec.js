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

const PATIENT_SUBJECT = {
  id: 2,
  subject_code: 'SUBJ-ivanov',
  display_name: 'Иванов И.И.',
  is_demo: false,
  is_archived: false,
}

const PATIENT_AUTH = {
  user: {
    id: 2,
    username: 'ivanov',
    role: 'patient',
    display_name: 'Иванов И.И.',
  },
  subject: PATIENT_SUBJECT,
}

describe('App tab switching with active test session', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    apiClient.getMe.mockResolvedValue(PATIENT_AUTH)
    apiClient.createSession.mockResolvedValue({
      session_code: 'SCH-test1234',
      subject: PATIENT_SUBJECT,
      status: 'in_progress',
      status_label: 'В процессе',
      mode: 'standard_5x5',
      conditions: { table_count: 5, grid_size: 5, show_timer: true },
      measurements: [],
      total_duration_ms: 0,
      total_errors: 0,
      indices: { available: false },
      is_saved: false,
    })
    apiClient.getProtocols.mockResolvedValue({
      subject: PATIENT_SUBJECT,
      total: 0,
      limit: 50,
      offset: 0,
      items: [],
    })
  })

  it('preserves active TestRunner session state when switching to history and back', async () => {
    const wrapper = mount(App)
    await flushPromises()

    await wrapper.get('[data-testid="start-test-btn"]').trigger('click')
    await flushPromises()

    expect(apiClient.createSession).toHaveBeenCalledTimes(1)
    expect(wrapper.find('[data-testid="test-active"]').exists()).toBe(true)

    await wrapper.get('[data-testid="cell-1"]').trigger('click')
    expect(wrapper.get('[data-testid="expected-number"]').text()).toBe('2')
    expect(wrapper.get('[data-testid="abort-test-btn"]').attributes('disabled')).toBeDefined()

    await wrapper.get('[data-testid="nav-history"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="history-view"]').exists()).toBe(true)

    await wrapper.get('[data-testid="nav-test"]').trigger('click')
    await flushPromises()

    expect(apiClient.createSession).toHaveBeenCalledTimes(1)
    expect(wrapper.find('[data-testid="test-active"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="expected-number"]').text()).toBe('2')
    expect(wrapper.get('[data-testid="abort-test-btn"]').attributes('disabled')).toBeDefined()

    wrapper.unmount()
  })
})
