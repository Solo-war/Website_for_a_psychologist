import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ProtocolCompare from '@/components/ProtocolCompare.vue'

function makeProtocol(overrides = {}) {
  return {
    protocol_code: 'PRT-aaa111',
    session_code: 'SCH-aaa111',
    status: 'completed',
    status_label: 'Завершён',
    tested_at: '2026-12-10T10:00:00Z',
    saved_at: '2026-12-10T10:05:00Z',
    total_duration_ms: 117600,
    total_errors: 4,
    indices: { available: true, er: 23.52, vr: 1.04, pu: 0.99, reason: null },
    measurements: [
      { table_number: 1, duration_ms: 24350, errors_count: 1 },
      { table_number: 2, duration_ms: 22100, errors_count: 0 },
      { table_number: 3, duration_ms: 25800, errors_count: 2 },
      { table_number: 4, duration_ms: 23400, errors_count: 0 },
      { table_number: 5, duration_ms: 21950, errors_count: 1 },
    ],
    ...overrides,
  }
}

describe('ProtocolCompare', () => {
  it('orders protocols chronologically and computes B - A deltas', () => {
    const earlier = makeProtocol({
      protocol_code: 'PRT-early',
      session_code: 'SCH-early',
      tested_at: '2026-12-10T10:00:00Z',
      total_duration_ms: 117600,
      total_errors: 4,
      indices: { available: true, er: 23.52, vr: 1.04, pu: 0.99, reason: null },
    })
    const later = makeProtocol({
      protocol_code: 'PRT-late',
      session_code: 'SCH-late',
      tested_at: '2026-12-12T10:00:00Z',
      total_duration_ms: 105200,
      total_errors: 2,
      indices: { available: true, er: 21.04, vr: 0.98, pu: 1.01, reason: null },
      measurements: [
        { table_number: 1, duration_ms: 20600, errors_count: 0 },
        { table_number: 2, duration_ms: 21000, errors_count: 1 },
        { table_number: 3, duration_ms: 21400, errors_count: 0 },
        { table_number: 4, duration_ms: 21250, errors_count: 1 },
        { table_number: 5, duration_ms: 20950, errors_count: 0 },
      ],
    })

    // Pass reversed order to verify chronological sorting (A = earlier, B = later).
    const wrapper = mount(ProtocolCompare, {
      props: { protocolA: later, protocolB: earlier },
    })

    expect(wrapper.get('[data-testid="compare-header-a"]').text()).toContain('SCH-early')
    expect(wrapper.get('[data-testid="compare-header-b"]').text()).toContain('SCH-late')

    const totalRow = wrapper.get('[data-testid="compare-row-total-duration"]')
    expect(totalRow.text()).toContain('117.60 с')
    expect(totalRow.text()).toContain('105.20 с')
    expect(totalRow.text()).toContain('-12.40 с')

    const errRow = wrapper.get('[data-testid="compare-row-total-errors"]')
    expect(errRow.text()).toContain('-2')

    const erRow = wrapper.get('[data-testid="compare-row-er"]')
    expect(erRow.text()).toContain('23.52 с')
    expect(erRow.text()).toContain('21.04 с')
    expect(erRow.text()).toContain('-2.48 с')

    expect(wrapper.get('[data-testid="compare-row-vr"]').text()).toContain('-0.06')
    expect(wrapper.get('[data-testid="compare-row-pu"]').text()).toContain('+0.02')
    expect(wrapper.get('[data-testid="compare-row-table-1"]').text()).toContain('-3.75 с')
    expect(wrapper.get('[data-testid="compare-row-total-duration"] .delta-pill').classes()).toContain(
      'delta-better',
    )
    expect(wrapper.get('[data-testid="compare-row-vr"] .delta-pill').classes()).toContain(
      'delta-neutral',
    )
  })

  it('orders deterministically by saved_at then session_code when tested_at is equal', () => {
    const first = makeProtocol({
      session_code: 'SCH-01',
      tested_at: '2026-12-10T10:00:00Z',
      saved_at: '2026-12-10T10:01:00Z',
    })
    const second = makeProtocol({
      session_code: 'SCH-02',
      tested_at: '2026-12-10T10:00:00Z',
      saved_at: '2026-12-10T10:05:00Z',
    })
    const wrapper = mount(ProtocolCompare, {
      props: { protocolA: second, protocolB: first },
    })
    expect(wrapper.get('[data-testid="compare-header-a"]').text()).toContain('SCH-01')
    expect(wrapper.get('[data-testid="compare-header-b"]').text()).toContain('SCH-02')
  })

  it('renders dashes without NaN when indices are unavailable or a table is missing', () => {
    const a = makeProtocol({
      session_code: 'SCH-1',
      tested_at: '2026-12-10T10:00:00Z',
      indices: { available: false, er: null, vr: null, pu: null, reason: 'Недостаточно данных' },
      measurements: [
        { table_number: 1, duration_ms: 20000, errors_count: 0 },
        { table_number: 2, duration_ms: 21000, errors_count: 0 },
        { table_number: 3, duration_ms: 22000, errors_count: 0 },
        { table_number: 4, duration_ms: 23000, errors_count: 0 },
      ],
    })
    const b = makeProtocol({
      session_code: 'SCH-2',
      tested_at: '2026-12-10T10:00:00Z',
      saved_at: '2026-12-10T10:10:00Z',
    })

    const wrapper = mount(ProtocolCompare, {
      props: { protocolA: a, protocolB: b },
    })

    expect(wrapper.text()).not.toContain('NaN')
    expect(wrapper.get('[data-testid="compare-row-er"]').text()).toContain('—')
    expect(wrapper.get('[data-testid="compare-row-table-5"]').text()).toContain('—')
  })

  it('emits back when clicking back button', async () => {
    const wrapper = mount(ProtocolCompare, {
      props: {
        protocolA: makeProtocol({ session_code: 'SCH-1' }),
        protocolB: makeProtocol({ session_code: 'SCH-2', tested_at: '2026-12-11T10:00:00Z' }),
      },
    })

    await wrapper.get('[data-testid="compare-back-btn"]').trigger('click')
    expect(wrapper.emitted('back')).toHaveLength(1)
  })
})
