import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import AdminResultsView from '@/components/AdminResultsView.vue'
import AdminAllResultsView from '@/components/AdminAllResultsView.vue'
import * as apiClient from '@/api/client'
import { ApiError } from '@/api/client'

const SAMPLE_PATIENT = {
  id: 2,
  subject_code: 'SUBJ-admin1',
  display_name: 'Иванов И.И.',
  username: 'ivanov',
  is_archived: false,
  created_at: '2026-12-06T10:00:00Z',
  saved_protocols_count: 1,
}

const SAMPLE_PROTOCOL = {
  protocol_code: 'PRT-admin-test',
  session_code: 'SCH-admin-test',
  subject: {
    id: 2,
    subject_code: 'SUBJ-admin1',
    display_name: 'Иванов И.И.',
    is_demo: false,
    is_archived: false,
  },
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
    { table_number: 1, duration_ms: 12000, errors_count: 0 },
    { table_number: 2, duration_ms: 13000, errors_count: 1 },
  ],
  total_duration_ms: 25000,
  total_errors: 1,
  indices: { available: false, er: null, vr: null, pu: null, reason: 'N/A' },
  tested_at: '2026-12-06T10:05:00Z',
  saved_at: '2026-12-06T10:06:00Z',
}

const SAMPLE_SUMMARY = {
  total: 1,
  limit: 50,
  offset: 0,
  averages: {
    protocols_count: 1,
    avg_t1_ms: 12000,
    avg_t2_ms: 13000,
    avg_t3_ms: null,
    avg_t4_ms: null,
    avg_t5_ms: null,
    avg_total_duration_ms: 25000,
    avg_total_errors: 1,
    avg_er: null,
    avg_vr: null,
    avg_pu: null,
  },
  items: [
    {
      protocol_code: SAMPLE_PROTOCOL.protocol_code,
      session_code: SAMPLE_PROTOCOL.session_code,
      subject_code: SAMPLE_PATIENT.subject_code,
      display_name: SAMPLE_PATIENT.display_name,
      username: SAMPLE_PATIENT.username,
      is_archived: false,
      t1_ms: 12000,
      t2_ms: 13000,
      t3_ms: null,
      t4_ms: null,
      t5_ms: null,
      total_duration_ms: 25000,
      total_errors: 1,
      er: null,
      vr: null,
      pu: null,
      tested_at: SAMPLE_PROTOCOL.tested_at,
      saved_at: SAMPLE_PROTOCOL.saved_at,
    },
  ],
}

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    listAdminPatients: vi.fn(),
    getAdminPatientProtocols: vi.fn(),
    getAdminProtocolsSummary: vi.fn(),
    getAdminProtocol: vi.fn(),
    getProtocolReport: vi.fn(),
  }
})

let origCreateObjectURL
let origRevokeObjectURL
let createObjectURLSpy
let revokeObjectURLSpy
let anchorClickSpy

async function mountAndOpenDetail(View, openSelector) {
  const wrapper = mount(View)
  await flushPromises()
  expect(wrapper.find('[data-testid="report-btn"]').exists()).toBe(false)
  await wrapper.get(openSelector).trigger('click')
  await flushPromises()
  return wrapper
}

describe('Admin views report button', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })

    origCreateObjectURL = window.URL.createObjectURL
    origRevokeObjectURL = window.URL.revokeObjectURL
    createObjectURLSpy = vi.fn(() => 'blob:mock-admin-report')
    revokeObjectURLSpy = vi.fn()
    window.URL.createObjectURL = createObjectURLSpy
    window.URL.revokeObjectURL = revokeObjectURLSpy
    anchorClickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})

    apiClient.listAdminPatients.mockResolvedValue({
      total: 1,
      items: [SAMPLE_PATIENT],
    })
    apiClient.getAdminPatientProtocols.mockResolvedValue({
      subject: SAMPLE_PROTOCOL.subject,
      total: 1,
      limit: 50,
      offset: 0,
      items: [
        {
          protocol_code: SAMPLE_PROTOCOL.protocol_code,
          session_code: SAMPLE_PROTOCOL.session_code,
          status: 'completed',
          status_label: 'Завершён',
          total_duration_ms: 25000,
          total_errors: 1,
          tables_completed: 2,
          tested_at: SAMPLE_PROTOCOL.tested_at,
          saved_at: SAMPLE_PROTOCOL.saved_at,
        },
      ],
    })
    apiClient.getAdminProtocolsSummary.mockResolvedValue(SAMPLE_SUMMARY)
    apiClient.getAdminProtocol.mockResolvedValue(SAMPLE_PROTOCOL)
    apiClient.getProtocolReport.mockResolvedValue(
      new Response(new Blob(['%PDF-1.4 mock'], { type: 'application/pdf' }), { status: 200 }),
    )
  })

  afterEach(() => {
    vi.clearAllTimers()
    vi.useRealTimers()
    window.URL.createObjectURL = origCreateObjectURL
    window.URL.revokeObjectURL = origRevokeObjectURL
    anchorClickSpy.mockRestore()
  })

  it.each([
    [
      'AdminResultsView',
      AdminResultsView,
      '[data-testid="admin-protocol-item-SCH-admin-test"]',
      '[data-testid="admin-protocol-detail"]',
    ],
    [
      'AdminAllResultsView',
      AdminAllResultsView,
      '[data-testid="summary-open-protocol-btn"]',
      '[data-testid="admin-all-protocol-detail"]',
    ],
  ])('renders report button in %s when protocol detail is open', async (_name, View, openSelector, detailSelector) => {
    const wrapper = await mountAndOpenDetail(View, openSelector)

    expect(apiClient.getAdminProtocol).toHaveBeenCalledWith('SCH-admin-test')
    expect(wrapper.find(detailSelector).exists()).toBe(true)
    expect(wrapper.find('[data-testid="report-btn"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it.each([
    [
      'AdminResultsView',
      AdminResultsView,
      '[data-testid="admin-protocol-item-SCH-admin-test"]',
    ],
    [
      'AdminAllResultsView',
      AdminAllResultsView,
      '[data-testid="summary-open-protocol-btn"]',
    ],
  ])('calls getProtocolReport with isAdmin=true on click in %s', async (_name, View, openSelector) => {
    const wrapper = await mountAndOpenDetail(View, openSelector)

    await wrapper.get('[data-testid="report-btn"]').trigger('click')
    await flushPromises()

    expect(apiClient.getProtocolReport).toHaveBeenCalledWith('SCH-admin-test', true)
    expect(createObjectURLSpy).toHaveBeenCalledTimes(1)
    expect(anchorClickSpy).toHaveBeenCalledTimes(1)

    vi.advanceTimersByTime(1000)
    expect(revokeObjectURLSpy).toHaveBeenCalledWith('blob:mock-admin-report')
    wrapper.unmount()
  })

  it.each([
    [
      'AdminResultsView',
      AdminResultsView,
      '[data-testid="admin-protocol-item-SCH-admin-test"]',
      '[data-testid="admin-protocol-detail"]',
      '[data-testid="admin-back-to-list-btn"]',
    ],
    [
      'AdminAllResultsView',
      AdminAllResultsView,
      '[data-testid="summary-open-protocol-btn"]',
      '[data-testid="admin-all-protocol-detail"]',
      '[data-testid="summary-back-to-list-btn"]',
    ],
  ])(
    'renders ApiError message inside detail view in %s when report download fails',
    async (_name, View, openSelector, detailSelector, backSelector) => {
      apiClient.getProtocolReport.mockRejectedValueOnce(
        new ApiError('Недостаточно прав для отчёта.', { status: 403, code: 'FORBIDDEN' }),
      )

      const wrapper = await mountAndOpenDetail(View, openSelector)

      await wrapper.get('[data-testid="report-btn"]').trigger('click')
      await flushPromises()

      const detail = wrapper.get(detailSelector)
      expect(detail.get('[data-testid="protocol-detail-error"]').text()).toContain(
        'Недостаточно прав для отчёта.',
      )

      await wrapper.get(backSelector).trigger('click')
      expect(wrapper.find('[data-testid="protocol-detail-error"]').exists()).toBe(false)
      wrapper.unmount()
    },
  )

  it.each([
    [
      'AdminResultsView',
      AdminResultsView,
      '[data-testid="admin-protocol-item-SCH-admin-test"]',
    ],
    [
      'AdminAllResultsView',
      AdminAllResultsView,
      '[data-testid="summary-open-protocol-btn"]',
    ],
  ])(
    'triggers only one report request when report button is double-clicked in %s',
    async (_name, View, openSelector) => {
      let resolveReport
      apiClient.getProtocolReport.mockReturnValueOnce(
        new Promise((resolve) => {
          resolveReport = resolve
        }),
      )

      const wrapper = await mountAndOpenDetail(View, openSelector)
      const reportBtn = wrapper.get('[data-testid="report-btn"]')
      await reportBtn.trigger('click')
      await reportBtn.trigger('click')

      expect(reportBtn.element.disabled).toBe(true)
      expect(apiClient.getProtocolReport).toHaveBeenCalledTimes(1)

      resolveReport(
        new Response(new Blob(['%PDF-1.4 mock'], { type: 'application/pdf' }), { status: 200 }),
      )
      await flushPromises()

      expect(reportBtn.element.disabled).toBe(false)
      wrapper.unmount()
    },
  )

  it('preserves previously loaded summary when an invalid date range is submitted in AdminAllResultsView', async () => {
    const wrapper = mount(AdminAllResultsView)
    await flushPromises()

    await wrapper.get('[data-testid="summary-date-to"]').setValue('2026-12-01')
    await flushPromises()
    const callsBeforeInvalid = apiClient.getAdminProtocolsSummary.mock.calls.length

    await wrapper.get('[data-testid="summary-date-from"]').setValue('2026-12-06')
    await flushPromises()

    expect(wrapper.find('[data-testid="summary-date-error"]').exists()).toBe(true)
    expect(apiClient.getAdminProtocolsSummary).toHaveBeenCalledTimes(callsBeforeInvalid)
    expect(wrapper.find('[data-testid="admin-summary-table"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="admin-summary-averages"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('does not clobber in-flight protocol detail loading state when refreshing AdminAllResultsView summary', async () => {
    let resolveDetail
    apiClient.getAdminProtocol.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveDetail = resolve
      }),
    )

    const wrapper = mount(AdminAllResultsView)
    await flushPromises()

    await wrapper.get('[data-testid="summary-open-protocol-btn"]').trigger('click')
    expect(wrapper.get('[data-testid="summary-open-protocol-btn"]').element.disabled).toBe(true)
    expect(wrapper.get('[data-testid="summary-open-protocol-btn"]').text()).toBe('…')

    const refreshBtn = wrapper
      .findAll('button')
      .find((button) => button.text().trim() === 'Обновить')
    await refreshBtn.trigger('click')
    await flushPromises()

    expect(wrapper.get('[data-testid="summary-open-protocol-btn"]').element.disabled).toBe(true)
    expect(wrapper.get('[data-testid="summary-open-protocol-btn"]').text()).toBe('…')

    resolveDetail(SAMPLE_PROTOCOL)
    await flushPromises()

    expect(wrapper.find('[data-testid="admin-all-protocol-detail"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('renders aborted status badge in both list and detail view of AdminResultsView', async () => {
    apiClient.getAdminPatientProtocols.mockResolvedValueOnce({
      subject: SAMPLE_PROTOCOL.subject,
      total: 1,
      limit: 50,
      offset: 0,
      items: [
        {
          protocol_code: 'PRT-admin-aborted',
          session_code: 'SCH-admin-aborted',
          status: 'aborted',
          status_label: 'Прерван',
          total_duration_ms: 0,
          total_errors: 0,
          tables_completed: 0,
          tested_at: SAMPLE_PROTOCOL.tested_at,
          saved_at: SAMPLE_PROTOCOL.saved_at,
        },
      ],
    })
    apiClient.getAdminProtocol.mockResolvedValueOnce({
      ...SAMPLE_PROTOCOL,
      protocol_code: 'PRT-admin-aborted',
      session_code: 'SCH-admin-aborted',
      status: 'aborted',
      status_label: 'Прерван',
      measurements: [],
      total_duration_ms: 0,
      total_errors: 0,
    })

    const wrapper = mount(AdminResultsView)
    await flushPromises()

    const row = wrapper.get('[data-testid="admin-protocol-item-SCH-admin-aborted"]')
    expect(row.get('.badge-aborted').text()).toBe('Прерван')
    expect(row.find('.badge-completed').exists()).toBe(false)
    expect(row.text()).toContain('Таблиц: 0')

    await row.trigger('click')
    await flushPromises()

    const detail = wrapper.get('[data-testid="admin-protocol-detail"]')
    expect(detail.get('.badge-aborted').text()).toBe('Прерван')
    expect(detail.find('.badge-completed').exists()).toBe(false)
    expect(detail.text()).toContain('Тест прерван:')

    wrapper.unmount()
  })
})
