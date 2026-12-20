import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import HelpView from '@/components/HelpView.vue'

describe('HelpView', () => {
  it('renders methodology, formulas with unrounded ER note, worked example, interpretation, and disclaimer', () => {
    const wrapper = mount(HelpView)

    expect(wrapper.find('[data-testid="help-view"]').exists()).toBe(true)

    const formulas = wrapper.get('[data-testid="help-formulas"]').text()
    expect(formulas).toContain('ЭР')
    expect(formulas).toContain('ВР')
    expect(formulas).toContain('ПУ')
    expect(formulas).toContain('неокруглённое')

    const example = wrapper.get('[data-testid="help-example"]').text()
    for (const val of ['24.35', '22.10', '25.80', '23.40', '21.95', '117.60', '23.52', '1.04', '0.99']) {
      expect(example).toContain(val)
    }

    const interpretation = wrapper.get('[data-testid="help-interpretation"]').text()
    expect(interpretation).toContain('< 1,00')
    expect(interpretation).toContain('≥ 1,00')

    const disclaimer = wrapper.get('[data-testid="help-disclaimer"]').text()
    expect(disclaimer).toContain('не является медицинским диагнозом')
    expect(disclaimer).toContain('психолог')
  })

  it('emits go-to-test when clicking the action button', async () => {
    const wrapper = mount(HelpView)
    await wrapper.get('[data-testid="help-go-to-test-btn"]').trigger('click')
    expect(wrapper.emitted('go-to-test')).toHaveLength(1)
  })
})
