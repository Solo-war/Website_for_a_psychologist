import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import AdminAllResultsView from '@/components/AdminAllResultsView.vue'
import * as apiClient from '@/api/client'
import * as downloadUtils from '@/utils/download'

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    listAdminPatients: vi.fn(),
    getAdminProtocolsSummary: vi.fn(),
    getAdminProtocol: vi.fn(),
  }
})

vi.mock('@/utils/download', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    downloadCompareReportPdf: vi.fn(),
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
    is_archived: false,
    created_at: '2026-12-02T10:00:00Z',
    saved_protocols_count: 1,
  },
  {
    id: 4,
    subject_code: 'SUBJ-sidorov',
    display_name: 'Сидоров С.С.',
    username: 'sidorov',
    is_archived: false,
    created_at: '2026-12-03T10:00:00Z',
    saved_protocols_count: 1,
  },
]

const ROW_IVANOV = {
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
}

const ROW_PETROV = {
  protocol_code: 'PRT-2',
  session_code: 'SCH-2',
  subject_code: 'SUBJ-petrov',
  display_name: 'Петров П.П.',
  username: 'petrov',
  is_archived: false,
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
}

const ROW_SIDOROV = {
  protocol_code: 'PRT-3',
  session_code: 'SCH-3',
  subject_code: 'SUBJ-sidorov',
  display_name: 'Сидоров С.С.',
  username: 'sidorov',
  is_archived: false,
  t1_ms: 20000,
  t2_ms: 21000,
  t3_ms: 22000,
  t4_ms: 19000,
  t5_ms: 18000,
  total_duration_ms: 100000,
  total_errors: 0,
  er: 20.0,
  vr: 1.0,
  pu: 0.95,
  tested_at: '2026-12-07T11:00:00Z',
  saved_at: '2026-12-07T11:01:00Z',
}

function makeSummary(items) {
  return {
    total: items.length,
    limit: 50,
    offset: 0,
    averages: {
      protocols_count: items.length,
      avg_t1_ms: 20000,
      avg_t2_ms: 21000,
      avg_t3_ms: 22000,
      avg_t4_ms: 19000,
      avg_t5_ms: 18000,
      avg_total_duration_ms: 100000,
      avg_total_errors: 1,
      avg_er: 20.0,
      avg_vr: 1.0,
      avg_pu: 0.95,
    },
    items,
  }
}

const PROTOCOL_IVANOV = {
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

const PROTOCOL_PETROV = {
  protocol_code: 'PRT-2',
  session_code: 'SCH-2',
  subject: {
    id: 3,
    subject_code: 'SUBJ-petrov',
    display_name: 'Петров П.П.',
    is_demo: false,
    is_archived: false,
  },
  status: 'completed',
  status_label: 'Завершён',
  conditions: { table_count: 5, grid_size: 5, show_timer: true },
  measurements: [
    { table_number: 1, duration_ms: 16000, errors_count: 0 },
    { table_number: 2, duration_ms: 17000, errors_count: 0 },
    { table_number: 3, duration_ms: 18000, errors_count: 1 },
    { table_number: 4, duration_ms: 15000, errors_count: 0 },
    { table_number: 5, duration_ms: 14000, errors_count: 0 },
  ],
  total_duration_ms: 80000,
  total_errors: 1,
  indices: { available: true, er: 16.0, vr: 1.0, pu: 0.94, reason: null },
  tested_at: '2026-12-06T11:00:00Z',
  saved_at: '2026-12-06T11:01:00Z',
}

describe('AdminAllResultsView cross-patient protocol comparison', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    apiClient.listAdminPatients.mockResolvedValue({ total: 3, items: PATIENTS })
    apiClient.getAdminProtocolsSummary.mockImplementation(async ({ subjectCode }) => {
      if (subjectCode === 'SUBJ-petrov') return makeSummary([ROW_PETROV])
      if (subjectCode === 'SUBJ-ivanov') return makeSummary([ROW_IVANOV])
      if (subjectCode === 'SUBJ-sidorov') return makeSummary([ROW_SIDOROV])
      return makeSummary([ROW_PETROV, ROW_IVANOV, ROW_SIDOROV])
    })
    apiClient.getAdminProtocol.mockImplementation(async (sessionCode) => {
      if (sessionCode === 'SCH-1') return PROTOCOL_IVANOV
      if (sessionCode === 'SCH-2') return PROTOCOL_PETROV
      throw new Error(`Unexpected session code: ${sessionCode}`)
    })
    downloadUtils.downloadCompareReportPdf.mockResolvedValue(undefined)
  })

  it('persists selection across patient filter and reset, compares two protocols, and returns cleanly', async () => {
    const wrapper = mount(AdminAllResultsView)
    await flushPromises()

    expect(wrapper.find('[data-testid="compare-bar"]').exists()).toBe(false)

    await wrapper.get('[data-testid="all-results-compare-toggle-btn"]').trigger('click')
    expect(wrapper.find('[data-testid="compare-bar"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="compare-run-btn"]').element.disabled).toBe(true)

    // Pick Ivanov while unfiltered
    await wrapper.get('[data-testid="summary-compare-checkbox-SCH-1"]').setValue(true)
    const chipIvanov = wrapper.get('[data-testid="compare-chip-SCH-1"]')
    expect(chipIvanov.text()).toContain('Иванов И.И.')
    expect(chipIvanov.text()).toContain('PRT-1')
    expect(wrapper.get('[data-testid="compare-run-btn"]').element.disabled).toBe(true)

    // Filter to Petrov -> Ivanov chip must persist
    await wrapper.get('[data-testid="summary-patient-filter"]').setValue('SUBJ-petrov')
    await flushPromises()
    expect(wrapper.find('[data-testid="summary-compare-checkbox-SCH-1"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="compare-chip-SCH-1"]').text()).toContain('Иванов И.И.')

    // Pick Petrov
    await wrapper.get('[data-testid="summary-compare-checkbox-SCH-2"]').setValue(true)
    expect(wrapper.get('[data-testid="compare-chip-SCH-1"]').text()).toContain('Иванов И.И.')
    expect(wrapper.get('[data-testid="compare-chip-SCH-2"]').text()).toContain('Петров П.П.')
    expect(wrapper.get('[data-testid="compare-run-btn"]').element.disabled).toBe(false)

    // Resetting filters keeps selection intact
    await wrapper.get('[data-testid="summary-reset-filters-btn"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="compare-chip-SCH-1"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="compare-chip-SCH-2"]').exists()).toBe(true)
    // Third protocol checkbox is disabled while 2 are selected
    expect(wrapper.get('[data-testid="summary-compare-checkbox-SCH-3"]').element.disabled).toBe(true)

    // Run comparison
    await wrapper.get('[data-testid="compare-run-btn"]').trigger('click')
    await flushPromises()

    expect(apiClient.getAdminProtocol).toHaveBeenCalledTimes(2)
    expect(apiClient.getAdminProtocol).toHaveBeenNthCalledWith(1, 'SCH-1')
    expect(apiClient.getAdminProtocol).toHaveBeenNthCalledWith(2, 'SCH-2')

    const compareView = wrapper.get('[data-testid="protocol-compare"]')
    expect(compareView.text()).toContain('Иванов И.И.')
    expect(compareView.text()).toContain('Петров П.П.')
    expect(compareView.find('[data-testid="compare-report-btn"]').exists()).toBe(true)

    // Back returns to list with compare selection preserved
    await compareView.get('[data-testid="compare-back-btn"]').trigger('click')
    expect(wrapper.find('[data-testid="protocol-compare"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="compare-bar"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="compare-chip-SCH-1"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="compare-chip-SCH-2"]').exists()).toBe(true)

    // Cancel clears selection and exits compare mode
    await wrapper.get('[data-testid="compare-cancel-btn"]').trigger('click')
    expect(wrapper.find('[data-testid="compare-bar"]').exists()).toBe(false)

    wrapper.unmount()
  })

  it('persists selection across pagination changes', async () => {
    apiClient.getAdminProtocolsSummary
      .mockResolvedValueOnce({ ...makeSummary([ROW_IVANOV]), total: 51, offset: 0 })
      .mockResolvedValueOnce({ ...makeSummary([ROW_PETROV]), total: 51, offset: 50 })

    const wrapper = mount(AdminAllResultsView)
    await flushPromises()

    await wrapper.get('[data-testid="all-results-compare-toggle-btn"]').trigger('click')
    await wrapper.get('[data-testid="summary-compare-checkbox-SCH-1"]').setValue(true)

    await wrapper.get('[data-testid="pagination-next"]').trigger('click')
    await flushPromises()

    expect(wrapper.get('[data-testid="compare-chip-SCH-1"]').text()).toContain('Иванов И.И.')
    await wrapper.get('[data-testid="summary-compare-checkbox-SCH-2"]').setValue(true)
    expect(wrapper.get('[data-testid="compare-run-btn"]').element.disabled).toBe(false)

    wrapper.unmount()
  })

  it('removes a selected chip and allows picking another protocol', async () => {
    const wrapper = mount(AdminAllResultsView)
    await flushPromises()

    await wrapper.get('[data-testid="all-results-compare-toggle-btn"]').trigger('click')
    await wrapper.get('[data-testid="summary-compare-checkbox-SCH-1"]').setValue(true)
    await wrapper.get('[data-testid="summary-compare-checkbox-SCH-2"]').setValue(true)
    expect(wrapper.get('[data-testid="summary-compare-checkbox-SCH-3"]').element.disabled).toBe(true)

    await wrapper.get('[data-testid="compare-remove-SCH-1"]').trigger('click')
    expect(wrapper.find('[data-testid="compare-chip-SCH-1"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="compare-chip-SCH-2"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="compare-run-btn"]').element.disabled).toBe(true)
    expect(wrapper.get('[data-testid="summary-compare-checkbox-SCH-3"]').element.disabled).toBe(false)

    await wrapper.get('[data-testid="summary-compare-checkbox-SCH-3"]').setValue(true)
    expect(wrapper.get('[data-testid="compare-chip-SCH-3"]').text()).toContain('Сидоров С.С.')
    expect(wrapper.get('[data-testid="compare-run-btn"]').element.disabled).toBe(false)

    wrapper.unmount()
  })

  it('downloads unified compare PDF report, guards double clicks, and surfaces errors', async () => {
    let resolveDownload
    downloadUtils.downloadCompareReportPdf.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveDownload = resolve
      }),
    )

    const wrapper = mount(AdminAllResultsView)
    await flushPromises()

    await wrapper.get('[data-testid="all-results-compare-toggle-btn"]').trigger('click')
    await wrapper.get('[data-testid="summary-compare-checkbox-SCH-1"]').setValue(true)
    await wrapper.get('[data-testid="summary-compare-checkbox-SCH-2"]').setValue(true)
    await wrapper.get('[data-testid="compare-run-btn"]').trigger('click')
    await flushPromises()

    const reportBtn = wrapper.get('[data-testid="compare-report-btn"]')
    await reportBtn.trigger('click')
    await reportBtn.trigger('click')

    expect(reportBtn.element.disabled).toBe(true)
    expect(downloadUtils.downloadCompareReportPdf).toHaveBeenCalledTimes(1)
    expect(downloadUtils.downloadCompareReportPdf).toHaveBeenCalledWith({
      sessionA: 'SCH-1',
      sessionB: 'SCH-2',
    })

    resolveDownload()
    await flushPromises()
    expect(reportBtn.element.disabled).toBe(false)

    downloadUtils.downloadCompareReportPdf.mockRejectedValueOnce(
      new Error('Не удалось сформировать PDF сравнения.'),
    )
    await reportBtn.trigger('click')
    await flushPromises()

    expect(wrapper.get('[data-testid="compare-report-error"]').text()).toContain(
      'Не удалось сформировать PDF сравнения.',
    )

    wrapper.unmount()
  })

  it('shows an error and stays on the list if loading one of the selected protocols fails', async () => {
    apiClient.getAdminProtocol.mockImplementation(async (sessionCode) => {
      if (sessionCode === 'SCH-1') return PROTOCOL_IVANOV
      throw new Error('Протокол SCH-2 недоступен.')
    })

    const wrapper = mount(AdminAllResultsView)
    await flushPromises()

    await wrapper.get('[data-testid="all-results-compare-toggle-btn"]').trigger('click')
    await wrapper.get('[data-testid="summary-compare-checkbox-SCH-1"]').setValue(true)
    await wrapper.get('[data-testid="summary-compare-checkbox-SCH-2"]').setValue(true)
    await wrapper.get('[data-testid="compare-run-btn"]').trigger('click')
    await flushPromises()

    expect(wrapper.find('[data-testid="protocol-compare"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="protocol-detail-error"]').text()).toContain(
      'Протокол SCH-2 недоступен.',
    )
    expect(wrapper.find('[data-testid="compare-chip-SCH-1"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="compare-chip-SCH-2"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="compare-run-btn"]').element.disabled).toBe(false)

    wrapper.unmount()
  })
})
