export type ButtonVariant = 'primary' | 'secondary' | 'danger' | 'ghost';

const VARIANTS: Record<ButtonVariant, string> = {
  primary: 'bg-navy-900 text-white border-navy-900 hover:bg-navy-700',
  secondary: 'bg-surface text-ink border-border hover:bg-navy-50',
  danger: 'bg-surface text-danger border-danger hover:bg-red-50',
  ghost: 'border-transparent text-navy-700 hover:bg-navy-50',
};

export function buttonClass(variant: ButtonVariant = 'secondary', small = false) {
  const size = small ? 'h-7 px-2 text-xs' : 'h-8 px-3';
  return `inline-flex items-center justify-center gap-1.5 rounded border font-medium whitespace-nowrap disabled:cursor-not-allowed disabled:opacity-50 ${size} ${VARIANTS[variant]}`;
}

export const inputClass =
  'w-full rounded border border-border bg-surface px-2 h-8 text-sm disabled:bg-page disabled:text-muted aria-[invalid=true]:border-danger';
