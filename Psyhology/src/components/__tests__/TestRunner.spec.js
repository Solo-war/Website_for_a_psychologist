import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import TestRunner from '@/components/TestRunner.vue'
import * as apiClient from '@/api/client'

vi.mock('@/api/client', () => ({
  createSession: vi.fn(),
  recordTable: vi.fn(),
  abortSession: vi.fn(),
}))

const PATIENT_SUBJECT = {
  id: 1,
  subject_code: 'SUBJ-patient1',
  display_name: 'Пациент',
  is_demo: false,
  is_archived: false,
}

function makeSession(status = 'in_progress', measurements = []) {
  return {
    session_code: 'SCH-runner1',
    subject: PATIENT_SUBJECT,
    status,
    status_label: status === 'completed' ? 'Завершён' : 'В процессе',
    mode: 'standard_5x5',
    conditions: { table_count: 5, grid_size: 5, show_timer: true },
    measurements,
    total_duration_ms: measurements.reduce((acc, m) => acc + m.duration_ms, 0),
    total_errors: measurements.reduce((acc, m) => acc + m.errors_count, 0),
    indices: { available: false },
    is_saved: false,
  }
}

describe('TestRunner behavior', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    apiClient.createSession.mockResolvedValue(makeSession('in_progress', []))
  })

  it('wrong click locks abort without advancing expected number', async () => {
    const wrapper = mount(TestRunner)
    await wrapper.get('[data-testid="start-test-btn"]').trigger('click')
    await flushPromises()

    expect(wrapper.get('[data-testid="abort-test-btn"]').attributes('disabled')).toBeUndefined()

    await wrapper.get('[data-testid="cell-2"]').trigger('click')

    expect(wrapper.get('[data-testid="table-errors"]').text()).toBe('1')
    expect(wrapper.get('[data-testid="expected-number"]').text()).toBe('1')
    expect(wrapper.get('[data-testid="abort-test-btn"]').attributes('disabled')).toBeDefined()

    wrapper.unmount()
  })

  it('retries failed table submission without losing payload', async () => {
    apiClient.recordTable
      .mockRejectedValueOnce(new Error('Network down'))
      .mockResolvedValueOnce(
        makeSession('in_progress', [{ table_number: 1, duration_ms: 1500, errors_count: 0 }]),
      )

    const wrapper = mount(TestRunner)
    await wrapper.get('[data-testid="start-test-btn"]').trigger('click')
    await flushPromises()

    for (let n = 1; n <= 25; n += 1) {
      await wrapper.get(`[data-testid="cell-${n}"]`).trigger('click')
    }
    await flushPromises()

    expect(wrapper.find('[data-testid="test-action-error"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="cell-1"]').attributes('disabled')).toBeDefined()

    const retryBtn = wrapper.get('[data-testid="test-action-error"] button')
    await retryBtn.trigger('click')
    await flushPromises()

    expect(apiClient.recordTable).toHaveBeenCalledTimes(2)
    expect(wrapper.get('[data-testid="current-table"]').text()).toContain('Таблица 2 из 5')

    wrapper.unmount()
  })

  it('does not start a timer when session creation resolves after unmount', async () => {
    let resolveSession
    apiClient.createSession.mockReturnValueOnce(new Promise((resolve) => {
      resolveSession = resolve
    }))
    const frame = vi.spyOn(window, 'requestAnimationFrame')
    const wrapper = mount(TestRunner)
    await wrapper.get('[data-testid="start-test-btn"]').trigger('click')
    wrapper.unmount()
    resolveSession(makeSession())
    await flushPromises()
    const calls = frame.mock.calls.length
    frame.mockRestore()
    expect(calls).toBe(0)
  })

  it('keeps the grid locked until a lost abort response has been retried', async () => {
    apiClient.abortSession
      .mockRejectedValueOnce(new Error('Connection reset'))
      .mockResolvedValueOnce(makeSession('aborted'))
    const wrapper = mount(TestRunner)
    await wrapper.get('[data-testid="start-test-btn"]').trigger('click')
    await flushPromises()
    await wrapper.get('[data-testid="abort-test-btn"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="test-action-error"]').text()).toContain('Connection reset')
    expect(wrapper.get('[data-testid="cell-1"]').element.disabled).toBe(true)
    expect(wrapper.get('[data-testid="abort-test-btn"]').element.disabled).toBe(false)
    await wrapper.get('[data-testid="abort-test-btn"]').trigger('click')
    await flushPromises()
    expect(apiClient.abortSession.mock.calls).toEqual([
      ['SCH-runner1', 1], ['SCH-runner1', 1],
    ])
    expect(wrapper.emitted('session-finished')[0][0].status).toBe('aborted')
    wrapper.unmount()
  })

  it('keeps "Повторить прерывание" button enabled after failure and completes abort on retry', async () => {
    apiClient.abortSession
      .mockRejectedValueOnce(new Error('Temporary network failure'))
      .mockResolvedValueOnce(makeSession('aborted'))

    const wrapper = mount(TestRunner)
    await wrapper.get('[data-testid="start-test-btn"]').trigger('click')
    await flushPromises()

    const abortBtn = wrapper.get('[data-testid="abort-test-btn"]')
    await abortBtn.trigger('click')
    await flushPromises()

    expect(abortBtn.text()).toBe('Повторить прерывание')
    expect(abortBtn.attributes('disabled')).toBeUndefined()
    expect(wrapper.get('[data-testid="cell-1"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-testid="test-action-error"]').text()).toContain(
      'Temporary network failure',
    )

    await abortBtn.trigger('click')
    await flushPromises()

    expect(apiClient.abortSession).toHaveBeenCalledTimes(2)
    expect(apiClient.abortSession).toHaveBeenNthCalledWith(1, 'SCH-runner1', 1)
    expect(apiClient.abortSession).toHaveBeenNthCalledWith(2, 'SCH-runner1', 1)
    expect(wrapper.emitted('session-finished')).toHaveLength(1)
    expect(wrapper.emitted('session-finished')[0][0].status).toBe('aborted')
    wrapper.unmount()
  })
})
