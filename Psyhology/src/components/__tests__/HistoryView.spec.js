import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import HistoryView from '@/components/HistoryView.vue'
import { getProtocols } from '@/api/client'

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
