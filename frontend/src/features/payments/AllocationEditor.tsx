import { StatusBadge } from '../../components/Badge';
import { Table } from '../../components/DataTable';
import { inputClass } from '../../components/styles';
import { Button } from '../../components/ui';
import { formatDate } from '../../lib/format';
import { formatMoney, formatPaise } from '../../lib/money';
import type { Invoice } from '../../lib/types';
import { allocateOldestFirst, checkAllocations, type Allocations } from './allocation';

export function AllocationEditor({
  invoices,
  values,
  onChange,
  available,
}: {
  invoices: Invoice[];
  values: Allocations;
  onChange: (values: Allocations) => void;
  available: number | null;
}) {
  const { errors, total, over } = checkAllocations(invoices, values, available);
  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
        <p className="tabular-nums">
          Allocated <strong>{formatPaise(total)}</strong>
          {available !== null && !over && <> · Unallocated (advance) {formatPaise(available - total)}</>}
        </p>
        <div className="flex gap-2">
          <Button
            small
            disabled={!available}
            onClick={() => onChange(allocateOldestFirst(invoices, available ?? 0))}
          >
            Allocate oldest first
          </Button>
          <Button small onClick={() => onChange({})}>
            Clear
          </Button>
        </div>
      </div>
      {over && (
        <p role="alert" className="px-3 pb-2 text-danger">
          Allocations are {formatPaise(total - (available ?? 0))} more than the payment amount.
        </p>
      )}
      <Table
        caption="Open invoices"
        rows={invoices}
        rowKey={(i) => i.id}
        columns={[
          { header: 'Invoice', render: (i) => i.invoice_number },
          { header: 'Due', render: (i) => formatDate(i.due_date) },
          { header: 'Status', render: (i) => <StatusBadge status={i.status} /> },
          { header: 'Balance', numeric: true, render: (i) => formatMoney(i.balance) },
          {
            header: 'Apply (₹)',
            numeric: true,
            render: (i) => (
              <>
                <input
                  aria-label={`Amount for invoice ${i.invoice_number}`}
                  aria-invalid={Boolean(errors[i.id])}
                  inputMode="decimal"
                  className={`${inputClass} !w-32 text-right`}
                  value={values[i.id] ?? ''}
                  onChange={(e) => onChange({ ...values, [i.id]: e.target.value })}
                />
                {errors[i.id] && <div className="text-xs text-danger">{errors[i.id]}</div>}
              </>
            ),
          },
        ]}
      />
    </div>
  );
}
