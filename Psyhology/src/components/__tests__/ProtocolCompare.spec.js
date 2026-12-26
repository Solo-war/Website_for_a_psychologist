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
  it('renders aligned 3-column table without delta column and highlights better values', () => {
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
        { table_number: 2, duration_ms: 22100, errors_count: 1 }, // tie with earlier
        { table_number: 3, duration_ms: 21400, errors_count: 0 },
        { table_number: 4, duration_ms: 21250, errors_count: 1 },
        { table_number: 5, duration_ms: 20950, errors_count: 0 },
      ],
    })

    // Pass reversed order to verify chronological sorting (A = earlier, B = later).
    const wrapper = mount(ProtocolCompare, {
      props: { protocolA: later, protocolB: earlier },
    })

    expect(wrapper.text()).not.toContain('Разница')
    expect(wrapper.find('thead [data-testid="compare-header-a"]').text()).toContain('SCH-early')
    expect(wrapper.find('thead [data-testid="compare-header-b"]').text()).toContain('SCH-late')

    // Lower is better: total duration, errors, ER, tables
    expect(wrapper.get('[data-testid="compare-cell-b-total-duration"]').classes()).toContain(
      'cell-better',
    )
    expect(wrapper.get('[data-testid="compare-cell-a-total-duration"]').classes()).not.toContain(
      'cell-better',
    )
    expect(wrapper.get('[data-testid="compare-cell-b-total-errors"]').classes()).toContain(
      'cell-better',
    )
    expect(wrapper.get('[data-testid="compare-cell-b-er"]').classes()).toContain('cell-better')
    expect(wrapper.get('[data-testid="compare-cell-b-table-1"]').classes()).toContain('cell-better')

    // Tie: table 2 (22100 == 22100) -> neither highlighted
    expect(wrapper.get('[data-testid="compare-cell-a-table-2"]').classes()).not.toContain(
      'cell-better',
    )
    expect(wrapper.get('[data-testid="compare-cell-b-table-2"]').classes()).not.toContain(
      'cell-better',
    )

    // VR (0.98 < 1.04) highlights B; PU (0.99 < 1.01) highlights A
    expect(wrapper.get('[data-testid="compare-cell-b-vr"]').classes()).toContain('cell-better')
    expect(wrapper.get('[data-testid="compare-cell-a-vr"]').classes()).not.toContain('cell-better')
    expect(wrapper.get('[data-testid="compare-cell-a-pu"]').classes()).toContain('cell-better')
    expect(wrapper.get('[data-testid="compare-cell-b-pu"]').classes()).not.toContain('cell-better')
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

  it('renders dashes without NaN or highlighting when indices are unavailable or a table is missing', () => {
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
    expect(wrapper.get('[data-testid="compare-cell-a-er"]').text()).toContain('—')
    expect(wrapper.get('[data-testid="compare-cell-a-er"]').classes()).not.toContain('cell-better')
    expect(wrapper.get('[data-testid="compare-cell-b-er"]').classes()).not.toContain('cell-better')
    expect(wrapper.get('[data-testid="compare-cell-a-table-5"]').text()).toContain('—')
    expect(wrapper.get('[data-testid="compare-cell-b-table-5"]').classes()).not.toContain(
      'cell-better',
    )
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

  it('breaks ties by session_code, avoids highlighting equal VR/PU, and renders paired bars', () => {
    const a = makeProtocol({
      session_code: 'SCH-001',
      tested_at: '2026-12-10T10:00:00Z',
      saved_at: '2026-12-10T10:01:00Z',
      indices: { available: true, er: 23.52, vr: 1.0, pu: 1.0, reason: null },
    })
    const b = makeProtocol({
      session_code: 'SCH-002',
      tested_at: '2026-12-10T10:00:00Z',
      saved_at: '2026-12-10T10:01:00Z',
      indices: { available: true, er: 23.52, vr: 1.0, pu: 1.0, reason: null },
    })
    const wrapper = mount(ProtocolCompare, { props: { protocolA: b, protocolB: a } })

    expect(wrapper.get('[data-testid="compare-header-a"]').text()).toContain('SCH-001')
    expect(wrapper.get('[data-testid="compare-header-b"]').text()).toContain('SCH-002')
    expect(wrapper.get('[data-testid="compare-cell-a-vr"]').classes()).not.toContain('cell-better')
    expect(wrapper.get('[data-testid="compare-cell-b-vr"]').classes()).not.toContain('cell-better')
    expect(wrapper.get('[data-testid="compare-cell-a-pu"]').classes()).not.toContain('cell-better')
    expect(wrapper.get('[data-testid="compare-cell-b-pu"]').classes()).not.toContain('cell-better')

    const barFills = wrapper.findAll('.bar-fill')
    expect(barFills).toHaveLength(10)
    expect(barFills.some((el) => el.attributes('style')?.includes('width: 100%'))).toBe(true)
  })
})
