const money = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

const plain = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

/** $10,000.00 */
export const fmtMoney = (n: number | null | undefined) => (n == null || !Number.isFinite(n) ? '—' : money.format(n))

/** 191.42 (no currency symbol, thousands separators) */
export const fmtPrice = (n: number | null | undefined) => (n == null || !Number.isFinite(n) ? '—' : plain.format(n))

/** +0.75% / -1.20% */
export const fmtPct = (n: number | null | undefined) =>
  n == null || !Number.isFinite(n) ? '—' : `${n > 0 ? '+' : ''}${n.toFixed(2)}%`

/** +$12.50 / -$3.00 */
export const fmtSignedMoney = (n: number | null | undefined) =>
  n == null || !Number.isFinite(n) ? '—' : `${n > 0 ? '+' : n < 0 ? '-' : ''}${money.format(Math.abs(n))}`

/** Quantity with up to 4 decimals and no trailing zeros. */
export const fmtQty = (n: number) => Number(n.toFixed(4)).toLocaleString('en-US', { maximumFractionDigits: 4 })

export const fmtTime = (unixSeconds: number) =>
  new Date(unixSeconds * 1000).toLocaleTimeString('en-US', { hour12: false })

export const pnlColorClass = (n: number | null | undefined) =>
  n == null || n === 0 ? 'text-muted' : n > 0 ? 'text-up' : 'text-down'
