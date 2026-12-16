import { Link } from 'react-router-dom';
import { StatusBadge } from '../../components/Badge';
import { ListTable, type Column } from '../../components/DataTable';
import { DateFilter, FilterBar, SearchFilter, SelectFilter } from '../../components/filters';
import { Button } from '../../components/ui';
import { formatDate } from '../../lib/format';
import { label, METHODS, options } from '../../lib/labels';
import { formatMoney } from '../../lib/money';
import { useList } from '../../lib/query';
import type { Payment } from '../../lib/types';
import { useUrlState } from '../../lib/url';
import { PaymentDetailModal } from './PaymentDetailModal';

/** Payment table with its detail dialog (?payment=id). */
export function PaymentList({ customerId }: { customerId?: string }) {
  const url = useUrlState();
  const query = useList<Payment>('/payments', {
    page: url.page,
    sort: url.get('sort') || '-received_on',
    search: url.get('search'),
    method: url.get('method'),
    received_from: url.get('received_from'),
    received_to: url.get('received_to'),
    customer_id: customerId,
  });
  const selected = url.get('payment');
  const show = (id: string | null) => url.set({ payment: id, page: url.get('page') });

  const columns: Column<Payment>[] = [
    { header: 'Received', sortKey: 'received_on', render: (p) => formatDate(p.received_on) },
    {
      header: 'Customer',
      render: (p) => (
        <Link className="link" to={`/customers/${p.customer_id}`}>
          {p.customer_name}
        </Link>
      ),
    },
    { header: 'Method', render: (p) => label(p.method) },
    { header: 'Reference', render: (p) => p.reference ?? '—' },
    { header: 'Amount', numeric: true, sortKey: 'amount', render: (p) => formatMoney(p.amount) },
    { header: 'Unallocated', numeric: true, render: (p) => formatMoney(p.unallocated_amount) },
    { header: 'State', render: (p) => <StatusBadge status={p.reversed_at ? 'reversed' : 'active'} /> },
    {
      header: 'Details',
      render: (p) => (
        <Button small aria-label={`Open payment of ${formatMoney(p.amount)}`} onClick={() => show(p.id)}>
          Open
        </Button>
      ),
    },
  ];

  return (
    <>
      <FilterBar>
        <SearchFilter placeholder="Reference or customer" />
        <SelectFilter name="method" label="Method" options={options([...METHODS, 'opening_balance'])} />
        <DateFilter name="received_from" label="Received from" />
        <DateFilter name="received_to" label="Received to" />
      </FilterBar>
      <ListTable
        caption="Payments"
        query={query}
        columns={columns}
        rowKey={(p) => p.id}
        defaultSort="-received_on"
        empty={<p>No payments recorded for these filters.</p>}
      />
      {selected && <PaymentDetailModal id={selected} onClose={() => show(null)} />}
    </>
  );
}
