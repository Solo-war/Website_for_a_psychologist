import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import TimeBarChart from '@/components/TimeBarChart.vue'

it('labels fractional-second ticks and keeps very short or zero bars on the baseline', () => {
  const wrapper = mount(TimeBarChart, {
    props: { measurements: [
      { table_number: 1, duration_ms: 0, errors_count: 0 },
      { table_number: 2, duration_ms: 1, errors_count: 0 },
      { table_number: 3, duration_ms: 400, errors_count: 0 },
    ] },
  })
  expect(wrapper.findAll('.axis-label').map((tick) => tick.text()))
    .toEqual(['0 с', '0.5 с', '1 с', '1.5 с', '2 с'])
  const baseline = Number(wrapper.get('.axis-line').attributes('y1'))
  const bars = wrapper.findAll('.chart-bar')
  expect(Number(bars[0].attributes('height'))).toBe(0)
  for (const bar of bars) {
    expect(Number(bar.attributes('y')) + Number(bar.attributes('height'))).toBeCloseTo(baseline)
  }
  wrapper.unmount()
})
