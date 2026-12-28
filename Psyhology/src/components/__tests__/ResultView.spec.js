import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ResultView from '@/components/ResultView.vue'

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
    is_saved: true,
    started_at: '2026-12-20T10:00:00Z',
    finished_at: '2026-12-20T10:02:00Z',
    aborted_at_table_number: null,
    ...overrides,
  }
}

describe('ResultView', () => {
  it('shows auto-saved confirmation and hides manual save UI for completed session', async () => {
    const wrapper = mount(ResultView, {
      props: { session: makeSession() },
    })

    expect(wrapper.find('[data-testid="save-panel"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="save-protocol-btn"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="aborted-save-notice"]').exists()).toBe(false)

    const status = wrapper.get('[data-testid="result-status"]')
    expect(status.classes()).toContain('badge-completed')
    expect(status.text()).toContain('Завершён')

    const notice = wrapper.get('[data-testid="auto-saved-notice"]')
    expect(notice.classes()).toContain('alert-success')
    expect(notice.text()).toContain('Результат автоматически сохранён в историю.')

    await wrapper.get('[data-testid="open-history-btn"]').trigger('click')
    expect(wrapper.emitted('open-history')).toHaveLength(1)
    await wrapper.get('[data-testid="new-test-btn"]').trigger('click')
    expect(wrapper.emitted('restart')).toHaveLength(1)
    wrapper.unmount()
  })

  it('shows auto-saved notice and open-history button for aborted session with 0 tables', async () => {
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
    expect(wrapper.find('[data-testid="save-protocol-btn"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="aborted-save-notice"]').exists()).toBe(false)

    const status = wrapper.get('[data-testid="result-status"]')
    expect(status.classes()).toContain('badge-aborted')
    expect(status.text()).toContain('Прерван')

    const notice = wrapper.get('[data-testid="auto-saved-notice"]')
    expect(notice.classes()).toContain('alert-warning')
    expect(notice.text()).toContain('Попытка прервана и автоматически сохранена в историю.')

    await wrapper.get('[data-testid="open-history-btn"]').trigger('click')
    expect(wrapper.emitted('open-history')).toHaveLength(1)
    await wrapper.get('[data-testid="new-test-btn"]').trigger('click')
    expect(wrapper.emitted('restart')).toHaveLength(1)
    wrapper.unmount()
  })
})
