import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import HistoryView from '@/components/HistoryView.vue'
import {
  ApiError,
  getProtocol,
  getProtocolReport,
  getProtocols,
} from '@/api/client'

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    getProtocols: vi.fn(),
    getProtocol: vi.fn(),
    getProtocolReport: vi.fn(),
  }
})

const SAMPLE_LIST_ITEM = {
  protocol_code: 'PRT-test',
  session_code: 'SCH-test',
  status: 'completed',
  status_label: 'Завершён',
  total_duration_ms: 60000,
  total_errors: 0,
  tables_completed: 5,
  tested_at: '2026-12-06T10:05:00Z',
  saved_at: '2026-12-06T10:06:00Z',
}

const SAMPLE_PROTOCOL = {
  ...SAMPLE_LIST_ITEM,
  subject: { display_name: 'Тест', subject_code: 'SUBJ-1' },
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
    { table_number: 1, duration_ms: 12000, errors_count: 0 },
    { table_number: 2, duration_ms: 12000, errors_count: 0 },
  ],
  indices: { available: false, er: null, vr: null, pu: null, reason: 'N/A' },
}

let origCreateObjectURL
let origRevokeObjectURL
let createObjectURLSpy
let revokeObjectURLSpy
let anchorClickSpy

beforeEach(() => {
  vi.clearAllMocks()
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })

  origCreateObjectURL = window.URL.createObjectURL
  origRevokeObjectURL = window.URL.revokeObjectURL
  createObjectURLSpy = vi.fn(() => 'blob:mock-report')
  revokeObjectURLSpy = vi.fn()
  window.URL.createObjectURL = createObjectURLSpy
  window.URL.revokeObjectURL = revokeObjectURLSpy
  anchorClickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})

  getProtocols.mockResolvedValue({
    subject: { display_name: 'Тест', subject_code: 'SUBJ-1' },
    total: 1,
    limit: 50,
    offset: 0,
    items: [SAMPLE_LIST_ITEM],
  })
  getProtocol.mockResolvedValue(SAMPLE_PROTOCOL)
})

afterEach(() => {
  vi.clearAllTimers()
  vi.useRealTimers()
  window.URL.createObjectURL = origCreateObjectURL
  window.URL.revokeObjectURL = origRevokeObjectURL
  anchorClickSpy.mockRestore()
})

it('renders report button when protocol detail is open', async () => {
  const wrapper = mount(HistoryView, {
    props: { subject: { display_name: 'Тест', subject_code: 'SUBJ-1' } },
  })
  await flushPromises()

  expect(wrapper.find('[data-testid="report-btn"]').exists()).toBe(false)

  await wrapper.get('[data-testid="protocol-item-SCH-test"]').trigger('click')
  await flushPromises()

  expect(getProtocol).toHaveBeenCalledWith('SCH-test')
  expect(wrapper.find('[data-testid="protocol-detail"]').exists()).toBe(true)
  expect(wrapper.find('[data-testid="report-btn"]').exists()).toBe(true)
  wrapper.unmount()
})

it('calls getProtocolReport with session code and isAdmin=false on click', async () => {
  const mockBlob = new Blob(['%PDF-1.4 mock'], { type: 'application/pdf' })
  getProtocolReport.mockResolvedValue(new Response(mockBlob, { status: 200 }))

  const wrapper = mount(HistoryView, {
    props: { subject: { display_name: 'Тест', subject_code: 'SUBJ-1' } },
  })
  await flushPromises()

  await wrapper.get('[data-testid="protocol-item-SCH-test"]').trigger('click')
  await flushPromises()

  await wrapper.get('[data-testid="report-btn"]').trigger('click')
  await flushPromises()

  expect(getProtocolReport).toHaveBeenCalledWith('SCH-test', false)
  expect(createObjectURLSpy).toHaveBeenCalledTimes(1)
  expect(anchorClickSpy).toHaveBeenCalledTimes(1)

  vi.advanceTimersByTime(1000)
  expect(revokeObjectURLSpy).toHaveBeenCalledWith('blob:mock-report')
  wrapper.unmount()
})

it('renders ApiError message inside detail view when report download fails', async () => {
  getProtocolReport.mockRejectedValueOnce(
    new ApiError('Не удалось сформировать PDF-отчёт.', { status: 500, code: 'REPORT_FAILED' }),
  )

  const wrapper = mount(HistoryView, {
    props: { subject: { display_name: 'Тест', subject_code: 'SUBJ-1' } },
  })
  await flushPromises()

  await wrapper.get('[data-testid="protocol-item-SCH-test"]').trigger('click')
  await flushPromises()

  await wrapper.get('[data-testid="report-btn"]').trigger('click')
  await flushPromises()

  const detail = wrapper.get('[data-testid="protocol-detail"]')
  expect(detail.get('[data-testid="protocol-detail-error"]').text()).toContain(
    'Не удалось сформировать PDF-отчёт.',
  )

  await wrapper.get('[data-testid="back-to-history-btn"]').trigger('click')
  expect(wrapper.find('[data-testid="protocol-detail-error"]').exists()).toBe(false)
  wrapper.unmount()
})

it('triggers only one report request when report button is double-clicked while in flight', async () => {
  let resolveReport
  getProtocolReport.mockReturnValueOnce(
    new Promise((resolve) => {
      resolveReport = resolve
    }),
  )

  const wrapper = mount(HistoryView, {
    props: { subject: { display_name: 'Тест', subject_code: 'SUBJ-1' } },
  })
  await flushPromises()

  await wrapper.get('[data-testid="protocol-item-SCH-test"]').trigger('click')
  await flushPromises()

  const reportBtn = wrapper.get('[data-testid="report-btn"]')
  await reportBtn.trigger('click')
  await reportBtn.trigger('click')

  expect(reportBtn.element.disabled).toBe(true)
  expect(getProtocolReport).toHaveBeenCalledTimes(1)

  resolveReport(new Response(new Blob(['%PDF-1.4 mock'], { type: 'application/pdf' }), { status: 200 }))
  await flushPromises()

  expect(reportBtn.element.disabled).toBe(false)
  wrapper.unmount()
})
