import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as apiClient from '@/api/client'
import App from '@/App.vue'

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    getMe: vi.fn(),
    logout: vi.fn(),
    setUnauthorizedHandler: vi.fn(),
    createSession: vi.fn(),
    getProtocols: vi.fn(),
    listAdminPatients: vi.fn(),
  }
})

describe('App Help Tab («Справка»)', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    apiClient.getProtocols.mockResolvedValue({ total: 0, items: [], subject: null })
    apiClient.listAdminPatients.mockResolvedValue({ total: 0, items: [] })
  })

  it('shows Справка tab for patient, navigates to HelpView, and returns to TestRunner', async () => {
    apiClient.getMe.mockResolvedValue({
      user: { id: 2, username: 'patient1', role: 'patient', display_name: 'Иванов И.И.' },
      subject: { id: 1, subject_code: 'SUBJ-1', display_name: 'Иванов И.И.', is_demo: false, is_archived: false },
    })

    const wrapper = mount(App)
    await flushPromises()

    expect(wrapper.find('[data-testid="nav-help"]').exists()).toBe(true)
    await wrapper.get('[data-testid="nav-help"]').trigger('click')
    expect(wrapper.find('[data-testid="help-view"]').exists()).toBe(true)

    await wrapper.get('[data-testid="help-go-to-test-btn"]').trigger('click')
    expect(wrapper.find('[data-testid="help-view"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="test-intro"]').isVisible()).toBe(true)
    wrapper.unmount()
  })

  it('preserves active TestRunner state when switching to Справка and back', async () => {
    apiClient.getMe.mockResolvedValue({
      user: { id: 2, username: 'patient1', role: 'patient', display_name: 'Иванов И.И.' },
      subject: { id: 1, subject_code: 'SUBJ-1', display_name: 'Иванов И.И.', is_demo: false, is_archived: false },
    })
    apiClient.createSession.mockResolvedValue({
      session_code: 'SCH-keep',
      status: 'in_progress',
      status_label: 'В процессе',
      conditions: {
        mode: 'standard_5x5',
        table_count: 5,
        grid_size: 5,
        font_size: 'medium',
        contrast: 'standard',
        show_timer: true,
        sound_on_error: false,
      },
      measurements: [],
      total_duration_ms: 0,
      total_errors: 0,
      indices: { available: false, er: null, vr: null, pu: null, reason: null },
      is_saved: false,
      started_at: '2026-12-20T10:00:00Z',
      finished_at: null,
      aborted_at_table_number: null,
    })

    const wrapper = mount(App)
    await flushPromises()

    await wrapper.get('[data-testid="start-test-btn"]').trigger('click')
    await flushPromises()
    expect(apiClient.createSession).toHaveBeenCalledTimes(1)
    expect(wrapper.find('[data-testid="test-active"]').isVisible()).toBe(true)

    await wrapper.get('[data-testid="nav-help"]').trigger('click')
    expect(wrapper.find('[data-testid="help-view"]').exists()).toBe(true)

    await wrapper.get('[data-testid="nav-test"]').trigger('click')
    expect(wrapper.find('[data-testid="test-active"]').isVisible()).toBe(true)
    expect(apiClient.createSession).toHaveBeenCalledTimes(1)
    wrapper.unmount()
  })

  it('does not show Справка tab for admin', async () => {
    apiClient.getMe.mockResolvedValue({
      user: { id: 1, username: 'admin', role: 'admin', display_name: 'Психолог' },
      subject: null,
    })

    const wrapper = mount(App)
    await flushPromises()

    expect(wrapper.find('[data-testid="nav-help"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('resets activeTab from Справка to Тестирование after logout and re-login', async () => {
    apiClient.getMe.mockResolvedValue({
      user: { id: 2, username: 'patient1', role: 'patient', display_name: 'Иванов И.И.' },
      subject: { id: 1, subject_code: 'SUBJ-1', display_name: 'Иванов И.И.', is_demo: false, is_archived: false },
    })
    apiClient.logout.mockResolvedValue({ status: 'ok' })

    const wrapper = mount(App)
    await flushPromises()

    await wrapper.get('[data-testid="nav-help"]').trigger('click')
    expect(wrapper.find('[data-testid="help-view"]').exists()).toBe(true)

    await wrapper.get('[data-testid="logout-btn"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="login-view"]').exists()).toBe(true)

    wrapper.findComponent({ name: 'LoginView' }).vm.$emit('logged-in', {
      user: { id: 2, username: 'patient1', role: 'patient', display_name: 'Иванов И.И.' },
      subject: { id: 1, subject_code: 'SUBJ-1', display_name: 'Иванов И.И.', is_demo: false, is_archived: false },
    })
    await flushPromises()

    expect(wrapper.find('[data-testid="help-view"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="test-intro"]').isVisible()).toBe(true)
    wrapper.unmount()
  })
})
