/** Zod building blocks. Form values are strings; blanks are turned into null before sending. */
import { z } from 'zod';
import { toPaise } from './money';

// The production CSP forbids eval, which Zod would otherwise probe for.
z.config({ jitless: true });

export const required = (max: number, message = 'Required') =>
  z.string().trim().min(1, message).max(max, `At most ${max} characters`);

export const optional = (max: number) => z.string().max(max, `At most ${max} characters`);

export const money = z.string().refine((value) => {
  const paise = toPaise(value);
  return paise !== null && paise > 0;
}, 'Enter an amount above zero, with at most 2 decimals');

export const optionalMoney = z.string().refine((value) => {
  if (value.trim() === '') return true;
  const paise = toPaise(value);
  return paise !== null && paise >= 0;
}, 'Enter a valid amount with at most 2 decimals');

export const date = z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Choose a date');
export const optionalDate = z.string().regex(/^(\d{4}-\d{2}-\d{2})?$/, 'Choose a date');
export const email = z.string().trim().pipe(z.email('Enter a valid email address'));
export const optionalEmail = z.union([z.literal(''), z.email('Enter a valid email address')]);
export const password = z.string().min(10, 'At least 10 characters').max(128, 'At most 128 characters');
export const gstin = z
  .string()
  .regex(/^([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]{3})?$/, 'Enter a 15-character GSTIN in capitals, or leave blank');

/** "1,000.5" -> "1000.5" for the wire. */
export const wireMoney = (value: string) => value.replace(/[,\s₹]/g, '');

export function blanksToNull<T extends Record<string, unknown>>(values: T) {
  return Object.fromEntries(
    Object.entries(values).map(([key, value]) => [key, value === '' ? null : value]),
  ) as { [K in keyof T]: T[K] | null };
}
