import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import AdminAllResultsView from '@/components/AdminAllResultsView.vue'
import ProtocolSummary from '@/components/ProtocolSummary.vue'
import * as apiClient from '@/api/client'

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    listAdminPatients: vi.fn(),
    getAdminProtocolsSummary: vi.fn(),
    getAdminProtocol: vi.fn(),
  }
})

const PATIENTS = [
  {
    id: 2,
    subject_code: 'SUBJ-ivanov',
    display_name: 'Иванов И.И.',
    username: 'ivanov',
    is_archived: false,
    created_at: '2026-12-01T10:00:00Z',
    saved_protocols_count: 1,
  },
  {
    id: 3,
    subject_code: 'SUBJ-petrov',
    display_name: 'Петров П.П.',
    username: 'petrov',
    is_archived: true,
    created_at: '2026-12-02T10:00:00Z',
    saved_protocols_count: 1,
  },
]

const SUMMARY_ALL = {
  total: 2,
  limit: 50,
  offset: 0,
  averages: {
    protocols_count: 2,
    avg_t1_ms: 20000,
    avg_t2_ms: 21000,
    avg_t3_ms: 22000,
    avg_t4_ms: 19000,
    avg_t5_ms: 18000,
    avg_total_duration_ms: 100000,
    avg_total_errors: 1.5,
    avg_er: 20.0,
    avg_vr: 1.0,
    avg_pu: 0.95,
  },
  items: [
    {
      protocol_code: 'PRT-2',
      session_code: 'SCH-2',
      subject_code: 'SUBJ-petrov',
      display_name: 'Петров П.П.',
      username: 'petrov',
      is_archived: true,
      t1_ms: 16000,
      t2_ms: 17000,
      t3_ms: 18000,
      t4_ms: 15000,
      t5_ms: 14000,
      total_duration_ms: 80000,
      total_errors: 1,
      er: 16.0,
      vr: 1.0,
      pu: 0.94,
      tested_at: '2026-12-06T11:00:00Z',
      saved_at: '2026-12-06T11:01:00Z',
    },
    {
      protocol_code: 'PRT-1',
      session_code: 'SCH-1',
      subject_code: 'SUBJ-ivanov',
      display_name: 'Иванов И.И.',
      username: 'ivanov',
      is_archived: false,
      t1_ms: 24000,
      t2_ms: 25000,
      t3_ms: 26000,
      t4_ms: 23000,
      t5_ms: 22000,
      total_duration_ms: 120000,
      total_errors: 2,
      er: 24.0,
      vr: 1.0,
      pu: 0.96,
      tested_at: '2026-12-05T11:00:00Z',
      saved_at: '2026-12-05T11:01:00Z',
    },
  ],
}

const DETAIL_PROTOCOL = {
  protocol_code: 'PRT-1',
  session_code: 'SCH-1',
  subject: {
    id: 2,
    subject_code: 'SUBJ-ivanov',
    display_name: 'Иванов И.И.',
    is_demo: false,
    is_archived: false,
  },
  status: 'completed',
  status_label: 'Завершён',
  conditions: { table_count: 5, grid_size: 5, show_timer: true },
  measurements: [
    { table_number: 1, duration_ms: 24000, errors_count: 0 },
    { table_number: 2, duration_ms: 25000, errors_count: 1 },
    { table_number: 3, duration_ms: 26000, errors_count: 0 },
    { table_number: 4, duration_ms: 23000, errors_count: 1 },
    { table_number: 5, duration_ms: 22000, errors_count: 0 },
  ],
  total_duration_ms: 120000,
  total_errors: 2,
  indices: { available: true, er: 24.0, vr: 1.0, pu: 0.96, reason: null },
  tested_at: '2026-12-05T11:00:00Z',
  saved_at: '2026-12-05T11:01:00Z',
}

describe('AdminAllResultsView and ProtocolSummary indices', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    apiClient.listAdminPatients.mockResolvedValue({ total: 2, items: PATIENTS })
    apiClient.getAdminProtocolsSummary.mockResolvedValue(SUMMARY_ALL)
    apiClient.getAdminProtocol.mockResolvedValue(DETAIL_PROTOCOL)
  })

  it('loads all-results summary and displays averages across all patients', async () => {
    const wrapper = mount(AdminAllResultsView)
    await flushPromises()

    expect(apiClient.getAdminProtocolsSummary).toHaveBeenCalledWith({
      subjectCode: '',
      dateFrom: '',
      dateTo: '',
      includeArchived: true,
      includeCompleted: true,
      includeAborted: false,
      limit: 50,
      offset: 0,
    })

    expect(wrapper.get('[data-testid="filter-include-completed"]').element.checked).toBe(true)
    expect(wrapper.get('[data-testid="filter-include-aborted"]').element.checked).toBe(false)

    const avgBlock = wrapper.get('[data-testid="admin-summary-averages"]')
    expect(avgBlock.get('[data-testid="avg-protocols-count"]').text()).toContain('2')
    expect(avgBlock.get('[data-testid="avg-t1"]').text()).toBe('20.00 с')
    expect(avgBlock.get('[data-testid="avg-t5"]').text()).toBe('18.00 с')
    expect(avgBlock.get('[data-testid="avg-total-duration"]').text()).toBe('100.00 с')
    expect(avgBlock.get('[data-testid="avg-total-errors"]').text()).toBe('1.50')
    expect(avgBlock.get('[data-testid="avg-er"]').text()).toBe('20.00 с')
    expect(avgBlock.get('[data-testid="avg-vr"]').text()).toBe('1.00')
    expect(avgBlock.get('[data-testid="avg-pu"]').text()).toBe('0.95')

    const table = wrapper.get('[data-testid="admin-summary-table"]')
    expect(table.text()).toContain('Иванов И.И.')
    expect(table.text()).toContain('Петров П.П.')
    expect(table.text()).toContain('24.00 с')

    wrapper.unmount()
  })

  it('filters by patient/dates, validates reversed dates without fetching, and resets filters', async () => {
    const wrapper = mount(AdminAllResultsView)
    await flushPromises()

    await wrapper.get('[data-testid="summary-patient-filter"]').setValue('SUBJ-ivanov')
    await flushPromises()
    expect(apiClient.getAdminProtocolsSummary).toHaveBeenLastCalledWith({
      subjectCode: 'SUBJ-ivanov',
      dateFrom: '',
      dateTo: '',
      includeArchived: true,
      includeCompleted: true,
      includeAborted: false,
      limit: 50,
      offset: 0,
    })

    const callsBeforeInvalidDate = apiClient.getAdminProtocolsSummary.mock.calls.length
    await wrapper.get('[data-testid="summary-date-from"]').setValue('2026-12-06')
    await wrapper.get('[data-testid="summary-date-to"]').setValue('2026-12-01')
    await flushPromises()

    expect(wrapper.find('[data-testid="summary-date-error"]').exists()).toBe(true)
    // dateFrom change (with empty dateTo) triggers one request, dateTo making dateFrom > dateTo does NOT add a bad request
    expect(apiClient.getAdminProtocolsSummary).toHaveBeenCalledTimes(callsBeforeInvalidDate + 1)

    await wrapper.get('[data-testid="summary-reset-filters-btn"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="summary-date-error"]').exists()).toBe(false)
    expect(apiClient.getAdminProtocolsSummary).toHaveBeenLastCalledWith({
      subjectCode: '',
      dateFrom: '',
      dateTo: '',
      includeArchived: true,
      includeCompleted: true,
      includeAborted: false,
      limit: 50,
      offset: 0,
    })

    wrapper.unmount()
  })

  it('opens detailed protocol view from summary table and returns back to list', async () => {
    const wrapper = mount(AdminAllResultsView)
    await flushPromises()

    const openButtons = wrapper.findAll('[data-testid="summary-open-protocol-btn"]')
    expect(openButtons).toHaveLength(2)
    await openButtons[1].trigger('click')
    await flushPromises()

    expect(apiClient.getAdminProtocol).toHaveBeenCalledWith('SCH-1')
    const detail = wrapper.get('[data-testid="admin-all-protocol-detail"]')
    expect(detail.text()).toContain('PRT-1')
    const detailIndices = detail.get('[data-testid="indices-block"]')
    expect(detailIndices.text()).toContain('24.00 с')
    expect(detailIndices.text()).not.toContain('Доступны')
    expect(detailIndices.find('[data-testid="indices-unavailable-badge"]').exists()).toBe(false)

    await wrapper.get('[data-testid="summary-back-to-list-btn"]').trigger('click')
    expect(wrapper.find('[data-testid="admin-all-protocol-detail"]').exists()).toBe(false)

    wrapper.unmount()
  })

  it('renders unavailable indices reason cleanly when indices.available is false', () => {
    const wrapper = mount(ProtocolSummary, {
      props: {
        conditions: { table_count: 5, grid_size: 5 },
        measurements: [{ table_number: 1, duration_ms: 10000, errors_count: 0 }],
        totalDurationMs: 10000,
        totalErrors: 0,
        indices: {
          available: false,
          er: null,
          vr: null,
          pu: null,
          reason: 'Индексы ЭР, ВР и ПУ доступны только после завершения всех 5 таблиц.',
        },
      },
    })

    const badge = wrapper.get('[data-testid="indices-unavailable-badge"]')
    expect(badge.text()).toBe('Недоступны')
    expect(wrapper.get('[data-testid="indices-block"]').text()).toContain('Недоступно')
    expect(wrapper.get('[data-testid="indices-reason"]').text()).toContain(
      'после завершения всех 5 таблиц',
    )

    wrapper.unmount()
  })

  it('synchronizes includeArchived checkbox with archived patient selection', async () => {
    const wrapper = mount(AdminAllResultsView)
    await flushPromises()

    // Uncheck includeArchived while all patients selected -> sends includeArchived: false
    await wrapper.get('[data-testid="summary-include-archived"]').setValue(false)
    await flushPromises()
    expect(apiClient.getAdminProtocolsSummary).toHaveBeenLastCalledWith(
      expect.objectContaining({ subjectCode: '', includeArchived: false }),
    )

    // Selecting archived patient auto-enables includeArchived so results aren't hidden
    await wrapper.get('[data-testid="summary-patient-filter"]').setValue('SUBJ-petrov')
    await flushPromises()
    expect(wrapper.get('[data-testid="summary-include-archived"]').element.checked).toBe(true)
    expect(apiClient.getAdminProtocolsSummary).toHaveBeenLastCalledWith(
      expect.objectContaining({ subjectCode: 'SUBJ-petrov', includeArchived: true }),
    )

    // Unchecking includeArchived while archived patient is selected resets patient filter to all
    await wrapper.get('[data-testid="summary-include-archived"]').setValue(false)
    await flushPromises()
    expect(wrapper.get('[data-testid="summary-patient-filter"]').element.value).toBe('')
    expect(apiClient.getAdminProtocolsSummary).toHaveBeenLastCalledWith(
      expect.objectContaining({ subjectCode: '', includeArchived: false }),
    )

    wrapper.unmount()
  })

  it('clears stale averages when a subsequent filtered summary request fails', async () => {
    const wrapper = mount(AdminAllResultsView)
    await flushPromises()

    expect(wrapper.get('[data-testid="avg-er"]').text()).toBe('20.00 с')

    apiClient.getAdminProtocolsSummary.mockRejectedValueOnce(new Error('Ошибка сети'))
    await wrapper.get('[data-testid="summary-patient-filter"]').setValue('SUBJ-ivanov')
    await flushPromises()

    expect(wrapper.text()).toContain('Ошибка сети')
    expect(wrapper.find('[data-testid="admin-summary-averages"]').exists()).toBe(false)

    wrapper.unmount()
  })

  it('keeps the newest summary when an earlier filter request finishes late', async () => {
    let resolveOld
    apiClient.getAdminProtocolsSummary.mockReturnValueOnce(new Promise((resolve) => {
      resolveOld = resolve
    }))
    const wrapper = mount(AdminAllResultsView)
    await flushPromises()
    apiClient.getAdminProtocolsSummary.mockResolvedValueOnce({
      ...SUMMARY_ALL,
      total: 1,
      items: [SUMMARY_ALL.items[1]],
      averages: { ...SUMMARY_ALL.averages, protocols_count: 1, avg_er: 24 },
    })
    await wrapper.get('[data-testid="summary-patient-filter"]').setValue('SUBJ-ivanov')
    await flushPromises()
    resolveOld(SUMMARY_ALL)
    await flushPromises()
    expect(wrapper.get('[data-testid="avg-er"]').text()).toBe('24.00 с')
    expect(wrapper.get('[data-testid="admin-summary-table"]').text()).not.toContain('Петров')
    wrapper.unmount()
  })

  it('does not open a stale protocol detail after changing the summary filter', async () => {
    let resolveDetail
    apiClient.getAdminProtocol.mockReturnValueOnce(new Promise((resolve) => {
      resolveDetail = resolve
    }))
    const wrapper = mount(AdminAllResultsView)
    await flushPromises()
    await wrapper.findAll('[data-testid="summary-open-protocol-btn"]')[1].trigger('click')
    await wrapper.get('[data-testid="summary-patient-filter"]').setValue('SUBJ-petrov')
    await flushPromises()
    resolveDetail(DETAIL_PROTOCOL)
    await flushPromises()
    expect(wrapper.find('[data-testid="admin-all-protocol-detail"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="admin-summary-table"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('lets the psychologist retry loading the patient filter independently of the summary', async () => {
    apiClient.listAdminPatients.mockRejectedValueOnce(new Error('Ошибка списка пациентов'))
    const wrapper = mount(AdminAllResultsView)
    await flushPromises()
    expect(wrapper.find('[data-testid="admin-summary-table"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="summary-patients-error"]').text()).toContain('Ошибка списка пациентов')
    await wrapper.get('[data-testid="summary-patients-retry"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="summary-patients-error"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="summary-patient-filter"]').findAll('option')).toHaveLength(3)
    wrapper.unmount()
  })

  it('recovers the first page when a concurrent archive removes the final page', async () => {
    const first = { ...SUMMARY_ALL, total: 51 }
    apiClient.getAdminProtocolsSummary
      .mockResolvedValueOnce(first)
      .mockResolvedValueOnce({ ...first, offset: 50, total: 2, items: [] })
      .mockResolvedValueOnce(SUMMARY_ALL)
    const wrapper = mount(AdminAllResultsView)
    await flushPromises()
    await wrapper.get('[data-testid="pagination-next"]').trigger('click')
    await flushPromises()
    expect(apiClient.getAdminProtocolsSummary).toHaveBeenLastCalledWith(
      expect.objectContaining({ offset: 0, limit: 50 }),
    )
    expect(wrapper.find('[data-testid="admin-summary-table"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('toggles completed and aborted status filters, shows empty state when both off, and renders aborted badge', async () => {
    const abortedRow = {
      protocol_code: 'PRT-ABORT-1',
      session_code: 'SCH-ABORT-1',
      subject_code: 'SUBJ-ivanov',
      display_name: 'Иванов И.И.',
      username: 'ivanov',
      is_archived: false,
      status: 'aborted',
      status_label: 'Прерван',
      tables_completed: 2,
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
      tested_at: '2026-12-07T11:00:00Z',
      saved_at: '2026-12-07T11:01:00Z',
    }
    const abortedDetail = {
      ...DETAIL_PROTOCOL,
      protocol_code: 'PRT-ABORT-1',
      session_code: 'SCH-ABORT-1',
      status: 'aborted',
      status_label: 'Прерван',
      measurements: [
        { table_number: 1, duration_ms: 12000, errors_count: 0 },
        { table_number: 2, duration_ms: 13000, errors_count: 1 },
      ],
      total_duration_ms: 25000,
      total_errors: 1,
      indices: { available: false, er: null, vr: null, pu: null, reason: 'Не завершены все 5 таблиц.' },
    }
    const emptySummary = {
      total: 0,
      limit: 50,
      offset: 0,
      averages: {
        protocols_count: 0,
        avg_t1_ms: null,
        avg_t2_ms: null,
        avg_t3_ms: null,
        avg_t4_ms: null,
        avg_t5_ms: null,
        avg_total_duration_ms: null,
        avg_total_errors: null,
        avg_er: null,
        avg_vr: null,
        avg_pu: null,
      },
      items: [],
    }

    apiClient.getAdminProtocolsSummary
      .mockResolvedValueOnce(SUMMARY_ALL)
      .mockResolvedValueOnce({ ...SUMMARY_ALL, total: 3, items: [abortedRow, ...SUMMARY_ALL.items] })
      .mockResolvedValueOnce({ ...SUMMARY_ALL, total: 1, items: [abortedRow] })
      .mockResolvedValueOnce(emptySummary)
      .mockResolvedValueOnce(SUMMARY_ALL)
    apiClient.getAdminProtocol.mockResolvedValueOnce(abortedDetail)

    const wrapper = mount(AdminAllResultsView)
    await flushPromises()

    expect(apiClient.getAdminProtocolsSummary).toHaveBeenLastCalledWith(
      expect.objectContaining({ includeCompleted: true, includeAborted: false }),
    )

    // Enable aborted filter -> both true, aborted row renders Прерван badge + 2/5 табл.
    await wrapper.get('[data-testid="filter-include-aborted"]').setValue(true)
    await flushPromises()
    expect(apiClient.getAdminProtocolsSummary).toHaveBeenLastCalledWith(
      expect.objectContaining({ includeCompleted: true, includeAborted: true }),
    )
    const tableText = wrapper.get('[data-testid="admin-summary-table"]').text()
    expect(tableText).toContain('Прерван')
    expect(tableText).toContain('2/5 табл.')
    expect(tableText).toContain('Завершён')
    expect(wrapper.find('[data-testid="admin-summary-table"] .badge-aborted').text()).toBe('Прерван')
    expect(wrapper.find('[data-testid="admin-summary-table"] .badge-completed').text()).toBe('Завершён')

    // Disable completed filter -> only aborted
    await wrapper.get('[data-testid="filter-include-completed"]').setValue(false)
    await flushPromises()
    expect(apiClient.getAdminProtocolsSummary).toHaveBeenLastCalledWith(
      expect.objectContaining({ includeCompleted: false, includeAborted: true }),
    )
    expect(wrapper.findAll('[data-testid="admin-summary-table"] tbody tr')).toHaveLength(1)

    // Open aborted detail and verify badge + timestamp label
    await wrapper.get('[data-testid="summary-open-protocol-btn"]').trigger('click')
    await flushPromises()
    const detail = wrapper.get('[data-testid="admin-all-protocol-detail"]')
    expect(detail.find('.badge-aborted').text()).toBe('Прерван')
    expect(detail.text()).toContain('Тест прерван:')
    await wrapper.get('[data-testid="summary-back-to-list-btn"]').trigger('click')

    // Disable aborted filter too -> both false, clean empty state
    await wrapper.get('[data-testid="filter-include-aborted"]').setValue(false)
    await flushPromises()
    expect(apiClient.getAdminProtocolsSummary).toHaveBeenLastCalledWith(
      expect.objectContaining({ includeCompleted: false, includeAborted: false }),
    )
    expect(wrapper.find('[data-testid="admin-summary-empty"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="avg-protocols-count"]').text()).toContain('0')
    expect(wrapper.get('[data-testid="avg-er"]').text()).toBe('—')

    // Reset filters restores defaults
    await wrapper.get('[data-testid="summary-reset-filters-btn"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="filter-include-completed"]').element.checked).toBe(true)
    expect(wrapper.get('[data-testid="filter-include-aborted"]').element.checked).toBe(false)
    expect(apiClient.getAdminProtocolsSummary).toHaveBeenLastCalledWith(
      expect.objectContaining({ includeCompleted: true, includeAborted: false }),
    )

    wrapper.unmount()
  })
})
