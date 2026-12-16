import { label } from '../lib/labels';

type Tone = 'success' | 'warning' | 'danger' | 'neutral';

const TONES: Record<string, Tone> = {
  paid: 'success',
  resolved: 'success',
  fulfilled: 'success',
  done: 'success',
  active: 'success',
  confirmed: 'success',
  partially_paid: 'warning',
  partially_fulfilled: 'warning',
  waiting_for_customer: 'warning',
  waiting_for_internal: 'warning',
  under_investigation: 'warning',
  pending: 'warning',
  open: 'warning',
  invited: 'warning',
  needs_review: 'warning',
  overdue: 'danger',
  disputed: 'danger',
  missed: 'danger',
  past_due: 'danger',
  reversed: 'danger',
};

const CLASSES: Record<Tone, string> = {
  success: 'text-success border-success/40 bg-green-50',
  warning: 'text-warning border-warning/40 bg-amber-50',
  danger: 'text-danger border-danger/40 bg-red-50',
  neutral: 'text-muted border-border bg-page',
};

/** Status is always written out; colour only reinforces it. */
export function StatusBadge({ status }: { status: string }) {
  return (
    <span
      className={`inline-block rounded border px-1.5 text-xs font-medium whitespace-nowrap ${CLASSES[TONES[status] ?? 'neutral']}`}
    >
      {label(status)}
    </span>
  );
}
