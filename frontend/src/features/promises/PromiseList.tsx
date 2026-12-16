import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../app/authContext';
import { StatusBadge } from '../../components/Badge';
import { ListTable, type Column } from '../../components/DataTable';
import { FilterBar, SearchFilter, SelectFilter } from '../../components/filters';
import { Button } from '../../components/ui';
import { formatDate } from '../../lib/format';
import { options, PROMISE_STATUSES } from '../../lib/labels';
import { formatMoney } from '../../lib/money';
import { useList } from '../../lib/query';
import type { PaymentPromise } from '../../lib/types';
import { useUrlState } from '../../lib/url';
import { PromiseStatusModal } from './PromiseModals';

export function PromiseList({ customerId, invoiceId }: { customerId?: string; invoiceId?: string }) {
  const { can } = useAuth();
  const url = useUrlState();
  const [deciding, setDeciding] = useState<PaymentPromise | null>(null);
  const query = useList<PaymentPromise>('/promises', {
    page: url.page,
    sort: url.get('sort') || 'promised_date',
    search: url.get('search'),
    status: url.get('status'),
    needs_review: url.get('needs_review'),
    customer_id: customerId,
    invoice_id: invoiceId,
  });

  const columns: Column<PaymentPromise>[] = [
    {
      header: 'Promised for',
      sortKey: 'promised_date',
      render: (p) => (
        <>
          <span className="whitespace-nowrap">{formatDate(p.promised_date)}</span>
          {p.is_past_due && (
            <div>
              <StatusBadge status="past_due" />
            </div>
          )}
        </>
      ),
    },
    {
      header: 'Customer',
      render: (p) => (
        <Link className="link" to={`/customers/${p.customer_id}`}>
          {p.customer_name}
        </Link>
      ),
    },
    {
      header: 'Invoice',
      render: (p) => (
        <Link className="link" to={`/invoices/${p.invoice_id}`}>
          {p.invoice_number}
        </Link>
      ),
    },
    { header: 'Promised', numeric: true, sortKey: 'amount', render: (p) => formatMoney(p.amount) },
    { header: 'Received since', numeric: true, render: (p) => formatMoney(p.received_since_promise) },
    {
      header: 'Owner and note',
      render: (p) => (
        <div className="max-w-xs">
          {p.employee_name}
          {p.note && <div className="whitespace-pre-line text-muted">{p.note}</div>}
        </div>
      ),
    },
    {
      header: 'Status',
      render: (p) => (
        <div className="flex flex-wrap gap-1">
          <StatusBadge status={p.status} />
          {p.needs_review && <StatusBadge status="needs_review" />}
        </div>
      ),
    },
    {
      header: 'Actions',
      render: (p) =>
        can('followups:write') && !['fulfilled', 'cancelled'].includes(p.status) ? (
          <Button small onClick={() => setDeciding(p)}>
            Decide
          </Button>
        ) : null,
    },
  ];

  return (
    <>
      {!invoiceId && (
        <FilterBar>
          <SearchFilter placeholder="Customer or invoice number" />
          <SelectFilter name="status" label="Status" options={options(PROMISE_STATUSES)} />
          <SelectFilter
            name="needs_review"
            label="Money received"
            options={[
              { value: 'true', label: 'Needs review' },
              { value: 'false', label: 'No review needed' },
            ]}
          />
        </FilterBar>
      )}
      <ListTable
        caption="Payment promises"
        query={query}
        columns={columns}
        rowKey={(p) => p.id}
        defaultSort="promised_date"
        empty={<p>No payment promises here.</p>}
      />
      {deciding && <PromiseStatusModal promise={deciding} onClose={() => setDeciding(null)} />}
    </>
  );
}
