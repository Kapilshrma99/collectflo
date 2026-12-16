/**
 * Money arrives as decimal strings. Sums and comparisons are done in integer paise;
 * floating point is never used for anything saved or compared.
 */
const AMOUNT = /^(-?)(\d{1,13})(?:\.(\d{1,2}))?$/;

/** "1,234.5" -> 123450. Returns null for anything that is not an exact amount. */
export function toPaise(value: string | null | undefined): number | null {
  if (value === null || value === undefined) return null;
  const match = AMOUNT.exec(value.replace(/[,\s₹]/g, ''));
  if (!match) return null;
  const [, sign, rupees = '0', paise = ''] = match;
  const total = Number(rupees) * 100 + Number(paise.padEnd(2, '0'));
  if (!Number.isSafeInteger(total)) return null;
  return sign && total !== 0 ? -total : total;
}

/** 123450 -> "1234.50" */
export function fromPaise(paise: number): string {
  const sign = paise < 0 ? '-' : '';
  const digits = String(Math.abs(paise)).padStart(3, '0');
  return `${sign}${digits.slice(0, -2)}.${digits.slice(-2)}`;
}

export function sumPaise(values: readonly (string | null | undefined)[]): number {
  return values.reduce((total, value) => total + (toPaise(value) ?? 0), 0);
}

function group(whole: string): string {
  if (whole.length <= 3) return whole;
  const head = whole.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ',');
  return `${head},${whole.slice(-3)}`;
}

/** "1234567" -> "₹12,34,567.00" (Indian grouping). */
export function formatMoney(value: string | null | undefined): string {
  const paise = toPaise(value);
  if (paise === null) return '—';
  const [whole = '0', fraction = '00'] = fromPaise(Math.abs(paise)).split('.');
  return `${paise < 0 ? '-' : ''}₹${group(whole)}.${fraction}`;
}

export const formatPaise = (paise: number) => formatMoney(fromPaise(paise));

/** quantity (up to 3 decimals) x unit price, rounded half up to a paisa, as the server does. */
export function lineTotalPaise(quantity: string, unitPrice: string): number | null {
  const match = /^(\d{1,9})(?:\.(\d{1,3}))?$/.exec(quantity.trim());
  const price = toPaise(unitPrice);
  if (!match || price === null || price < 0) return null;
  const milli = BigInt(match[1] ?? '0') * 1000n + BigInt((match[2] ?? '').padEnd(3, '0'));
  return Number((milli * BigInt(price) + 500n) / 1000n);
}

/** Short axis labels for charts only. */
export function compactMoney(rupees: number): string {
  const trim = (n: number) => String(Math.round(n * 10) / 10);
  if (rupees >= 1e7) return `₹${trim(rupees / 1e7)}Cr`;
  if (rupees >= 1e5) return `₹${trim(rupees / 1e5)}L`;
  if (rupees >= 1e3) return `₹${trim(rupees / 1e3)}K`;
  return `₹${trim(rupees)}`;
}
