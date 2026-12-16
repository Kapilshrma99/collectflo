import { toPaise } from '../../lib/money';
import type { PaymentPromise } from '../../lib/types';

const TRANSITIONS: Record<string, string[]> = {
  pending: ['fulfilled', 'partially_fulfilled', 'missed', 'cancelled'],
  missed: ['fulfilled', 'partially_fulfilled', 'cancelled'],
  partially_fulfilled: ['fulfilled'],
};

/** Mirrors the server rules, so only decisions that can succeed are offered. */
export function allowedStatuses(promise: PaymentPromise, today: string) {
  const received = toPaise(promise.received_since_promise) ?? 0;
  return (TRANSITIONS[promise.status] ?? []).filter((status) => {
    if (status === 'fulfilled' || status === 'partially_fulfilled') return received > 0;
    if (status === 'missed') return promise.promised_date < today;
    return true;
  });
}
