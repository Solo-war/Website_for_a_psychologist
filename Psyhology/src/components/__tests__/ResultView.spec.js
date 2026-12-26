import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as apiClient from '@/api/client'
import ResultView from '@/components/ResultView.vue'

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    saveProtocol: vi.fn(),
  }
})

function makeSession(overrides = {}) {
  return {
    session_code: 'SCH-res1',
    subject: { id: 1, subject_code: 'SUBJ-1', display_name: 'Иванов И.И.', is_demo: false, is_archived: false },
    status: 'completed',
    status_label: 'Завершён',
    conditions: {
      mode: 'standard_5x5',
      table_count: 5,
      grid_size: 5,
      font_size: 'medium',
      contrast: 'standard',
      show_timer: true,
      sound_on_error: false,
    },
    measurements: [
      { table_number: 1, duration_ms: 24350, errors_count: 1 },
      { table_number: 2, duration_ms: 22100, errors_count: 0 },
      { table_number: 3, duration_ms: 25800, errors_count: 2 },
      { table_number: 4, duration_ms: 23400, errors_count: 0 },
      { table_number: 5, duration_ms: 21950, errors_count: 1 },
    ],
    total_duration_ms: 117600,
    total_errors: 4,
    indices: { available: true, er: 23.52, vr: 1.04, pu: 0.99, reason: null },
    is_saved: false,
    started_at: '2026-12-20T10:00:00Z',
    finished_at: '2026-12-20T10:02:00Z',
    aborted_at_table_number: null,
    ...overrides,
  }
}

describe('ResultView', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('hides save panel and shows notice for aborted session', () => {
    const wrapper = mount(ResultView, {
      props: {
        session: makeSession({
          status: 'aborted',
          status_label: 'Прерван',
          measurements: [],
          total_duration_ms: 0,
          total_errors: 0,
          indices: { available: false, er: null, vr: null, pu: null, reason: 'Сеанс прерван' },
        }),
      },
    })

    expect(wrapper.find('[data-testid="save-panel"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="aborted-save-notice"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="result-status"]').text()).toContain('Прерван')
    wrapper.unmount()
  })

  it('shows save error on failure and succeeds on retry, emitting session-saved', async () => {
    apiClient.saveProtocol
      .mockRejectedValueOnce(new apiClient.ApiError('Ошибка сохранения', { status: 500 }))
      .mockResolvedValueOnce({
        created: true,
        message: 'Результат сохранён',
        protocol: { protocol_code: 'PRT-ok1' },
      })

    const wrapper = mount(ResultView, {
      props: { session: makeSession() },
    })

    await wrapper.get('[data-testid="save-protocol-btn"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="save-error"]').text()).toContain('Ошибка сохранения')
    expect(wrapper.emitted('session-saved')).toBeUndefined()

    await wrapper.get('[data-testid="save-protocol-btn"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="save-error"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="save-confirmation"]').text()).toContain('PRT-ok1')
    expect(wrapper.get('[data-testid="save-protocol-btn"]').text()).toContain('Сохранить повторно')
    expect(wrapper.emitted('session-saved')).toEqual([['SCH-res1']])

    await wrapper.get('[data-testid="open-history-btn"]').trigger('click')
    expect(wrapper.emitted('open-history')).toHaveLength(1)
    await wrapper.get('[data-testid="new-test-btn"]').trigger('click')
    expect(wrapper.emitted('restart')).toHaveLength(1)
    wrapper.unmount()
  })
})
