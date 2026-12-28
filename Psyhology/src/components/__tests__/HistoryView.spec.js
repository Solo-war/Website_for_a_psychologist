import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import HistoryView from '@/components/HistoryView.vue'
import { getProtocol, getProtocols } from '@/api/client'

vi.mock('@/api/client', () => ({ getProtocols: vi.fn(), getProtocol: vi.fn() }))

it('allows reaching saved history beyond the first page', async () => {
  const firstItem = { session_code: 'SCH-new', protocol_code: 'PRT-new', total_duration_ms: 1000 }
  const firstPage = { total: 51, limit: 50, offset: 0, items: [firstItem] }
  getProtocols
    .mockResolvedValueOnce(firstPage)
    .mockResolvedValueOnce({
      ...firstPage, offset: 50,
      items: [{ ...firstItem, session_code: 'SCH-old' }],
    })
    .mockResolvedValueOnce(firstPage)
  const wrapper = mount(HistoryView)
  await flushPromises()
  await wrapper.get('[data-testid="pagination-next"]').trigger('click')
  await flushPromises()
  expect(getProtocols).toHaveBeenLastCalledWith({ limit: 50, offset: 50 })
  expect(wrapper.find('[data-testid="protocol-item-SCH-old"]').exists()).toBe(true)
  await wrapper.get('[data-testid="pagination-prev"]').trigger('click')
  await flushPromises()
  expect(wrapper.find('[data-testid="protocol-item-SCH-new"]').exists()).toBe(true)
  wrapper.unmount()
})

it('returns to an available page if the history shrinks while browsing', async () => {
  const item = { session_code: 'SCH-new', protocol_code: 'PRT-new', total_duration_ms: 1000 }
  const first = { total: 51, limit: 50, offset: 0, items: [item] }
  getProtocols
    .mockResolvedValueOnce(first)
    .mockResolvedValueOnce({ ...first, offset: 50, total: 1, items: [] })
    .mockResolvedValueOnce({ ...first, total: 1 })
  const wrapper = mount(HistoryView)
  await flushPromises()
  await wrapper.get('[data-testid="pagination-next"]').trigger('click')
  await flushPromises()
  expect(getProtocols).toHaveBeenLastCalledWith({ limit: 50, offset: 0 })
  expect(wrapper.find('[data-testid="protocol-item-SCH-new"]').exists()).toBe(true)
  wrapper.unmount()
})

it('shows automatic-save copy in empty history state', async () => {
  getProtocols.mockResolvedValueOnce({ total: 0, limit: 50, offset: 0, items: [] })
  const wrapper = mount(HistoryView)
  await flushPromises()
  const empty = wrapper.get('[data-testid="history-empty"]')
  expect(empty.text()).toContain('Завершённые и прерванные попытки появляются здесь автоматически.')
  expect(empty.text()).not.toContain('Сохранить')
  wrapper.unmount()
})

it('renders real completed and aborted badges in list, compare mode, and detail view', async () => {
  const completed = {
    session_code: 'SCH-done',
    protocol_code: 'PRT-done',
    status: 'completed',
    status_label: 'Завершён',
    tables_completed: 5,
    total_duration_ms: 50000,
    total_errors: 1,
    tested_at: '2026-12-28T10:00:00Z',
    saved_at: '2026-12-28T10:00:00Z',
  }
  const aborted = {
    session_code: 'SCH-abort',
    protocol_code: 'PRT-abort',
    status: 'aborted',
    status_label: 'Прерван',
    tables_completed: 0,
    total_duration_ms: 0,
    total_errors: 0,
    tested_at: '2026-12-28T10:05:00Z',
    saved_at: '2026-12-28T10:05:00Z',
  }
  getProtocols.mockResolvedValueOnce({
    total: 2,
    limit: 50,
    offset: 0,
    items: [aborted, completed],
  })
  getProtocol.mockResolvedValueOnce({
    ...aborted,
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
    indices: { available: false, er: null, vr: null, pu: null, reason: 'Сеанс прерван' },
  })

  const wrapper = mount(HistoryView)
  await flushPromises()

  const abortedRow = wrapper.get('[data-testid="protocol-item-SCH-abort"]')
  expect(abortedRow.get('.badge').classes()).toContain('badge-aborted')
  expect(abortedRow.get('.badge').text()).toBe('Прерван')
  expect(abortedRow.text()).toContain('Таблиц: 0')

  const completedRow = wrapper.get('[data-testid="protocol-item-SCH-done"]')
  expect(completedRow.get('.badge').classes()).toContain('badge-completed')
  expect(completedRow.get('.badge').text()).toBe('Завершён')

  await wrapper.get('[data-testid="history-compare-toggle-btn"]').trigger('click')
  expect(wrapper.get('[data-testid="protocol-item-SCH-abort"] .badge').classes()).toContain(
    'badge-aborted',
  )
  expect(wrapper.get('[data-testid="protocol-item-SCH-done"] .badge').classes()).toContain(
    'badge-completed',
  )
  await wrapper.get('[data-testid="compare-cancel-btn"]').trigger('click')

  await wrapper.get('[data-testid="protocol-item-SCH-abort"]').trigger('click')
  await flushPromises()
  const detailStatus = wrapper.get('[data-testid="protocol-detail-status"]')
  expect(detailStatus.classes()).toContain('badge-aborted')
  expect(detailStatus.text()).toBe('Прерван')
  expect(wrapper.get('[data-testid="protocol-detail"]').text()).toContain('Тест прерван:')
  wrapper.unmount()
})
