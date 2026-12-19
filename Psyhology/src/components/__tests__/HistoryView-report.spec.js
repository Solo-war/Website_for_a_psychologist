import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import HistoryView from '@/components/HistoryView.vue'
import { getProtocolReport } from '@/api/client'

vi.mock('@/api/client', () => ({
  getProtocols: vi.fn(),
  getProtocol: vi.fn(),
  getProtocolReport: vi.fn(),
}))

it('renders report button when protocol detail is open', async () => {
  const wrapper = mount(HistoryView, {
    props: { subject: { display_name: 'Тест', subject_code: 'SUBJ-1' } },
  })
  await flushPromises()

  expect(wrapper.find('[data-testid="report-btn"]').exists()).toBe(false)

  wrapper.vm.selectedProtocol = {
    protocol_code: 'PRT-test',
    session_code: 'SCH-test',
  }
  await wrapper.vm.$nextTick()
  await flushPromises()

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

  wrapper.vm.selectedProtocol = {
    protocol_code: 'PRT-test',
    session_code: 'SCH-test',
  }
  await wrapper.vm.$nextTick()
  await flushPromises()

  await wrapper.get('[data-testid="report-btn"]').trigger('click')
  await flushPromises()

  expect(getProtocolReport).toHaveBeenCalledWith('SCH-test', false)
  wrapper.unmount()
})
