import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as apiClient from '@/api/client'
import HistoryView from '@/components/HistoryView.vue'

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    getProtocols: vi.fn(),
    getProtocol: vi.fn(),
    getProtocolReport: vi.fn(),
  }
})

function makeListItem(sessionCode, protocolCode, testedAt) {
  return {
    protocol_code: protocolCode,
    session_code: sessionCode,
    status: 'completed',
    status_label: 'Завершён',
    total_duration_ms: 117600,
    total_errors: 4,
    tables_completed: 5,
    tested_at: testedAt,
    saved_at: testedAt,
  }
}

function makeFullProtocol(sessionCode, protocolCode, testedAt, totalDurationMs) {
  return {
    protocol_code: protocolCode,
    session_code: sessionCode,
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
    total_duration_ms: totalDurationMs,
    total_errors: 4,
    indices: { available: true, er: 23.52, vr: 1.04, pu: 0.99, reason: null },
    tested_at: testedAt,
    saved_at: testedAt,
  }
}

describe('HistoryView compare mode (UC-07)', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('disables compare toggle when fewer than 2 protocols exist', async () => {
    apiClient.getProtocols.mockResolvedValue({
      total: 1,
      items: [makeListItem('SCH-1', 'PRT-1', '2026-12-10T10:00:00Z')],
      subject: { display_name: 'Иванов И.И.' },
    })

    const wrapper = mount(HistoryView)
    await flushPromises()

    const toggleBtn = wrapper.get('[data-testid="history-compare-toggle-btn"]')
    expect(toggleBtn.attributes('disabled')).toBeDefined()
    wrapper.unmount()
  })

  it('selects 2 protocols, fetches both in parallel, and renders ProtocolCompare', async () => {
    apiClient.getProtocols.mockResolvedValue({
      total: 3,
      items: [
        makeListItem('SCH-3', 'PRT-3', '2026-12-12T10:00:00Z'),
        makeListItem('SCH-2', 'PRT-2', '2026-12-11T10:00:00Z'),
        makeListItem('SCH-1', 'PRT-1', '2026-12-10T10:00:00Z'),
      ],
      subject: { display_name: 'Иванов И.И.' },
    })
    apiClient.getProtocol
      .mockResolvedValueOnce(makeFullProtocol('SCH-1', 'PRT-1', '2026-12-10T10:00:00Z', 117600))
      .mockResolvedValueOnce(makeFullProtocol('SCH-2', 'PRT-2', '2026-12-11T10:00:00Z', 105200))

    const wrapper = mount(HistoryView)
    await flushPromises()

    await wrapper.get('[data-testid="history-compare-toggle-btn"]').trigger('click')
    expect(wrapper.find('[data-testid="compare-bar"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="compare-run-btn"]').attributes('disabled')).toBeDefined()

    await wrapper.get('[data-testid="compare-checkbox-SCH-1"]').setValue(true)
    await wrapper.get('[data-testid="compare-checkbox-SCH-2"]').setValue(true)

    // Third checkbox should be disabled while 2 are selected; unchecking re-enables it
    const cb3 = wrapper.get('[data-testid="compare-checkbox-SCH-3"]')
    expect(cb3.attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-testid="compare-selected-count"]').text()).toContain('2 из 2')
    expect(wrapper.get('[data-testid="protocol-item-SCH-1"]').text()).toContain('Выбрано')
    expect(wrapper.get('[data-testid="protocol-item-SCH-3"]').text()).toContain('Выбрать')

    await wrapper.get('[data-testid="compare-checkbox-SCH-1"]').setValue(false)
    expect(cb3.attributes('disabled')).toBeUndefined()
    await wrapper.get('[data-testid="compare-checkbox-SCH-1"]').setValue(true)

    await wrapper.get('[data-testid="compare-run-btn"]').trigger('click')
    await flushPromises()

    expect(apiClient.getProtocol).toHaveBeenCalledTimes(2)
    expect(wrapper.find('[data-testid="protocol-compare"]').exists()).toBe(true)

    await wrapper.get('[data-testid="compare-back-btn"]').trigger('click')
    expect(wrapper.find('[data-testid="protocol-compare"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="history-view"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('shows error banner and does not open compare view if one getProtocol call fails', async () => {
    apiClient.getProtocols.mockResolvedValue({
      total: 2,
      items: [
        makeListItem('SCH-2', 'PRT-2', '2026-12-11T10:00:00Z'),
        makeListItem('SCH-1', 'PRT-1', '2026-12-10T10:00:00Z'),
      ],
      subject: { display_name: 'Иванов И.И.' },
    })
    apiClient.getProtocol
      .mockResolvedValueOnce(makeFullProtocol('SCH-1', 'PRT-1', '2026-12-10T10:00:00Z', 117600))
      .mockRejectedValueOnce(new apiClient.ApiError('Ошибка загрузки протокола', { status: 500 }))

    const wrapper = mount(HistoryView)
    await flushPromises()

    await wrapper.get('[data-testid="history-compare-toggle-btn"]').trigger('click')
    await wrapper.get('[data-testid="compare-checkbox-SCH-1"]').setValue(true)
    await wrapper.get('[data-testid="compare-checkbox-SCH-2"]').setValue(true)
    await wrapper.get('[data-testid="compare-run-btn"]').trigger('click')
    await flushPromises()

    expect(wrapper.find('[data-testid="protocol-compare"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="protocol-detail-error"]').text()).toContain(
      'Ошибка загрузки протокола',
    )
    expect(wrapper.get('[data-testid="compare-run-btn"]').attributes('disabled')).toBeUndefined()
    await wrapper.get('[data-testid="compare-cancel-btn"]').trigger('click')
    expect(wrapper.find('[data-testid="compare-bar"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('discards stale compare response when list reloads while compare is in flight', async () => {
    apiClient.getProtocols.mockResolvedValue({
      total: 2,
      items: [
        makeListItem('SCH-2', 'PRT-2', '2026-12-11T10:00:00Z'),
        makeListItem('SCH-1', 'PRT-1', '2026-12-10T10:00:00Z'),
      ],
      subject: { display_name: 'Иванов И.И.' },
    })

    let resolveSecond
    apiClient.getProtocol
      .mockResolvedValueOnce(makeFullProtocol('SCH-1', 'PRT-1', '2026-12-10T10:00:00Z', 117600))
      .mockReturnValueOnce(new Promise((resolve) => { resolveSecond = resolve }))

    const wrapper = mount(HistoryView)
    await flushPromises()

    await wrapper.get('[data-testid="history-compare-toggle-btn"]').trigger('click')
    await wrapper.get('[data-testid="compare-checkbox-SCH-1"]').setValue(true)
    await wrapper.get('[data-testid="compare-checkbox-SCH-2"]').setValue(true)
    await wrapper.get('[data-testid="compare-run-btn"]').trigger('click')

    // Reload list while compare fetch is still pending
    await wrapper.get('[data-testid="history-refresh-btn"]').trigger('click')
    resolveSecond(makeFullProtocol('SCH-2', 'PRT-2', '2026-12-11T10:00:00Z', 105200))
    await flushPromises()

    expect(wrapper.find('[data-testid="protocol-compare"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="compare-bar"]').exists()).toBe(false)
    wrapper.unmount()
  })
})
