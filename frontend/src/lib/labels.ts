const LABELS: Record<string, string> = {
  upi: 'UPI',
  tax_gst: 'Tax / GST',
  tds: 'TDS',
  whatsapp: 'WhatsApp',
  not_due: 'Not due',
  '1_30': '1–30 days',
  '31_60': '31–60 days',
  '61_90': '61–90 days',
  '90_plus': 'Over 90 days',
};

export function label(value: string | null | undefined): string {
  if (!value) return '—';
  const known = LABELS[value];
  if (known) return known;
  const words = value.replace(/_/g, ' ');
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export const options = (values: readonly string[]) => values.map((value) => ({ value, label: label(value) }));

export const DISPUTE_CATEGORIES = [
  'quantity_mismatch',
  'delivery_not_received',
  'damaged_goods',
  'pricing_mismatch',
  'tax_gst',
  'missing_documentation',
  'quality',
  'invoice_incorrect',
  'other',
] as const;
export const ACTIVE_DISPUTE_STATUSES = [
  'open',
  'under_investigation',
  'waiting_for_customer',
  'waiting_for_internal',
] as const;
export const DISPUTE_STATUSES = [...ACTIVE_DISPUTE_STATUSES, 'resolved', 'rejected'] as const;
export const CHANNELS = ['phone', 'whatsapp', 'email', 'in_person', 'other'] as const;
export const METHODS = ['bank_transfer', 'upi', 'cheque', 'cash', 'other'] as const;
export const ADJUSTMENT_KINDS = ['credit_note', 'tds', 'write_off'] as const;
export const PROMISE_STATUSES = ['pending', 'fulfilled', 'partially_fulfilled', 'missed', 'cancelled'] as const;
export const INVOICE_STATUSES = [
  'draft',
  'unpaid',
  'partially_paid',
  'paid',
  'overdue',
  'disputed',
  'cancelled',
] as const;
