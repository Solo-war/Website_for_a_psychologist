import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import AdminResultsView from '@/components/AdminResultsView.vue'
import AdminAllResultsView from '@/components/AdminAllResultsView.vue'
import * as apiClient from '@/api/client'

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

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal()
  return {
    ...actual,
    getAdminProtocol: vi.fn(),
    getProtocolReport: vi.fn(),
  }
})

describe('Admin views report button', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    apiClient.getAdminProtocol.mockResolvedValue(SAMPLE_PROTOCOL)
    apiClient.getProtocolReport.mockResolvedValue(
      new Response(new Blob(['%PDF-1.4 mock'], { type: 'application/pdf' }), { status: 200 })
    )
  })

  it.each([
    [AdminResultsView, 'admin-protocol-detail'],
    [AdminAllResultsView, 'admin-all-protocol-detail'],
  ])('renders report button in %s when protocol detail is open', async (View, testid) => {
    const wrapper = mount(View)
    await flushPromises()

    expect(wrapper.find('[data-testid="report-btn"]').exists()).toBe(false)

    wrapper.vm.selectedProtocol = { ...SAMPLE_PROTOCOL }
    await wrapper.vm.$nextTick()
    await flushPromises()

    expect(wrapper.find('[data-testid="report-btn"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it.each([
    [AdminResultsView],
    [AdminAllResultsView],
  ])('calls getProtocolReport with isAdmin=true on click', async (View) => {
    const wrapper = mount(View)
    await flushPromises()

    wrapper.vm.selectedProtocol = { ...SAMPLE_PROTOCOL }
    await wrapper.vm.$nextTick()
    await flushPromises()

    await wrapper.get('[data-testid="report-btn"]').trigger('click')
    await flushPromises()

    expect(apiClient.getProtocolReport).toHaveBeenCalledWith('SCH-admin-test', true)
    wrapper.unmount()
  })
})
