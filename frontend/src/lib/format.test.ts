import { describe, expect, it } from 'vitest'
import { fmtMoney, fmtPct, fmtPrice, fmtQty, fmtSignedMoney } from './format'

describe('formatters', () => {
  it('formats money and prices to 2dp', () => {
    expect(fmtMoney(10000)).toBe('$10,000.00')
    expect(fmtPrice(191.4)).toBe('191.40')
    expect(fmtMoney(null)).toBe('—')
  })
  it('formats signed values', () => {
    expect(fmtPct(0.754)).toBe('+0.75%')
    expect(fmtPct(-1.2)).toBe('-1.20%')
    expect(fmtSignedMoney(-3)).toBe('-$3.00')
    expect(fmtSignedMoney(12.5)).toBe('+$12.50')
  })
  it('formats quantities to at most 4dp', () => {
    expect(fmtQty(10)).toBe('10')
    expect(fmtQty(0.123456)).toBe('0.1235')
  })
})
