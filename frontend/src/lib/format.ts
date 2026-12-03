const usd = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const isNum = (v: number | null | undefined): v is number => v != null && Number.isFinite(v);

export function formatUsd(value: number | null | undefined): string {
  return isNum(value) ? usd.format(value) : "—";
}

/** Price without a currency sign, e.g. "1,234.50". */
export function formatPrice(value: number | null | undefined): string {
  if (!isNum(value)) return "—";
  return value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export function formatSignedUsd(value: number | null | undefined): string {
  if (!isNum(value)) return "—";
  const sign = value > 0 ? "+" : value < 0 ? "-" : "";
  return sign + usd.format(Math.abs(value));
}

export function formatPercent(value: number | null | undefined): string {
  if (!isNum(value)) return "—";
  return `${value > 0 ? "+" : ""}${value.toFixed(2)}%`;
}

/** Up to 4 decimals for fractional shares, no trailing zeros. */
export function formatQuantity(value: number): string {
  return value.toLocaleString("en-US", { maximumFractionDigits: 4 });
}

/** Tailwind text colour class for a signed number. */
export function signClass(value: number | null | undefined): string {
  if (!isNum(value) || Math.abs(value) < 0.005) return "text-muted";
  return value > 0 ? "text-up" : "text-down";
}
