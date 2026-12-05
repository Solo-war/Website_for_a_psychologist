import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '@/App.vue'
import * as apiClient from '@/api/client'

vi.mock('@/api/client', () => ({
  getDemoSubject: vi.fn(),
  createSession: vi.fn(),
  getProtocols: vi.fn(),
  recordTable: vi.fn(),
  abortSession: vi.fn(),
}))

const DEMO_SUBJECT = {
  id: 1,
  subject_code: 'demo-subject',
  display_name: 'Демонстрационный испытуемый',
  is_demo: true,
  is_archived: false,
}

describe('App tab switching with active test session', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    apiClient.getDemoSubject.mockResolvedValue(DEMO_SUBJECT)
    apiClient.createSession.mockResolvedValue({
      session_code: 'SCH-test1234',
      subject: DEMO_SUBJECT,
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
      subject: DEMO_SUBJECT,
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
