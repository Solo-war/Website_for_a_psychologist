import { describe, expect, it } from 'vitest'
import {
  formatConditionsList,
  formatDateTime,
  formatSeconds,
  generateShuffledGrid,
} from '@/utils/format'

describe('format utilities', () => {
  it('formats milliseconds to seconds with two decimals and handles invalid inputs', () => {
    expect(formatSeconds(24350)).toBe('24.35 с')
    expect(formatSeconds(-50)).toBe('0.00 с')
    expect(formatSeconds(null)).toBe('—')
    expect(formatSeconds(Number.NaN)).toBe('—')
    expect(formatSeconds(NaN)).toBe('—')
    expect(formatSeconds(Infinity)).toBe('—')
    expect(formatSeconds(-Infinity)).toBe('—')
  })

  it('formats valid ISO datetime strings and returns em-dash for invalid values', () => {
    expect(formatDateTime(null)).toBe('—')
    expect(formatDateTime('not-a-date')).toBe('—')
    expect(formatDateTime('2026-12-05T13:12:00Z')).not.toBe('—')
    expect(formatDateTime('2026-12-05T23:59:59Z', 'UTC')).toContain('05.12.2026')
  })

  it('formats TestConditions summary items for standard_5x5', () => {
    const items = formatConditionsList({
      mode: 'standard_5x5',
      table_count: 5,
      grid_size: 5,
      font_size: 'medium',
      contrast: 'standard',
      show_timer: true,
      sound_on_error: false,
    })
    expect(items.find((i) => i.key === 'mode')?.value).toBe('Стандартный 5 × 5')
    expect(items.find((i) => i.key === 'grid')?.value).toBe('5 табл. (5 × 5)')
  })

  it('generates a complete permutation of 1..25 without duplicates', () => {
    const grid = generateShuffledGrid(25)
    expect(grid).toHaveLength(25)
    expect([...grid].sort((a, b) => a - b)).toEqual(
      Array.from({ length: 25 }, (_, i) => i + 1),
    )
  })
})
