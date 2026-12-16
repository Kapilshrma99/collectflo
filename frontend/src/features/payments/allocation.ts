import { fromPaise, toPaise } from '../../lib/money';
import type { Invoice } from '../../lib/types';

export type Allocations = Record<string, string>;

/** Allocation totals and problems, all in integer paise. `available` is null until an amount is typed. */
export function checkAllocations(invoices: Invoice[], values: Allocations, available: number | null) {
  const errors: Record<string, string> = {};
  const rows: { invoice_id: string; amount: string }[] = [];
  let total = 0;
  for (const invoice of invoices) {
    const text = (values[invoice.id] ?? '').trim();
    if (!text) continue;
    const paise = toPaise(text);
    if (paise === null || paise < 0) errors[invoice.id] = 'Enter a valid amount';
    else if (paise > (toPaise(invoice.balance) ?? 0)) errors[invoice.id] = 'More than the balance';
    else if (paise > 0) {
      total += paise;
      rows.push({ invoice_id: invoice.id, amount: fromPaise(paise) });
    }
  }
  const over = available !== null && total > available;
  return { errors, rows, total, over, valid: Object.keys(errors).length === 0 && !over };
}

/** Oldest due first (the invoices arrive sorted by due date). */
export function allocateOldestFirst(invoices: Invoice[], available: number): Allocations {
  const result: Allocations = {};
  let left = available;
  for (const invoice of invoices) {
    const take = Math.min(left, toPaise(invoice.balance) ?? 0);
    if (take <= 0) continue;
    result[invoice.id] = fromPaise(take);
    left -= take;
  }
  return result;
}
