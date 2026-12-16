import { Link } from 'react-router-dom';
import { StatusBadge } from '../../components/Badge';
import { ListTable, type Column } from '../../components/DataTable';
import { FilterBar, SearchFilter, SelectFilter } from '../../components/filters';
import { formatDate } from '../../lib/format';
import { DISPUTE_CATEGORIES, DISPUTE_STATUSES, label, options } from '../../lib/labels';
import { formatMoney } from '../../lib/money';
import { useMemberOptions } from '../../lib/org';
import { useList } from '../../lib/query';
import type { Dispute } from '../../lib/types';
import { useUrlState } from '../../lib/url';

const columns: Column<Dispute>[] = [
  {
    header: 'Dispute',
    render: (d) => (
      <Link className="link font-medium" to={`/disputes/${d.id}`}>
        {label(d.category)}
      </Link>
    ),
  },
  {
    header: 'Customer',
    render: (d) => (
      <Link className="link" to={`/customers/${d.customer_id}`}>
        {d.customer_name}
      </Link>
    ),
  },
  {
    header: 'Invoice',
    render: (d) => (
      <Link className="link" to={`/invoices/${d.invoice_id}`}>
        {d.invoice_number}
      </Link>
    ),
  },
  {
    header: 'Disputed',
    numeric: true,
    sortKey: 'disputed_amount',
    render: (d) => formatMoney(d.disputed_amount),
  },
  { header: 'Owner', render: (d) => d.assigned_name ?? 'Unassigned' },
  { header: 'Raised', sortKey: 'created_at', render: (d) => formatDate(d.created_at) },
  { header: 'Status', render: (d) => <StatusBadge status={d.status} /> },
];

export function DisputeList({ customerId, invoiceId }: { customerId?: string; invoiceId?: string }) {
  const url = useUrlState();
  const members = useMemberOptions();
  const query = useList<Dispute>('/disputes', {
    page: url.page,
    sort: url.get('sort') || '-created_at',
    search: url.get('search'),
    status: url.get('status'),
    active: url.get('active'),
    category: url.get('category'),
    assigned_to: url.get('assigned_to'),
    customer_id: customerId,
    invoice_id: invoiceId,
  });
  return (
    <>
      {!invoiceId && (
        <FilterBar>
          <SearchFilter placeholder="Invoice number or customer" />
          <SelectFilter
            name="active"
            label="State"
            options={[
              { value: 'true', label: 'Active' },
              { value: 'false', label: 'Closed' },
            ]}
          />
          <SelectFilter name="status" label="Status" options={options(DISPUTE_STATUSES)} />
          <SelectFilter name="category" label="Category" options={options(DISPUTE_CATEGORIES)} />
          <SelectFilter name="assigned_to" label="Owner" options={members} />
        </FilterBar>
      )}
      <ListTable
        caption="Disputes"
        query={query}
        columns={columns}
        rowKey={(d) => d.id}
        defaultSort="-created_at"
        empty={<p>No disputes here. Raise one from an invoice when a customer contests it.</p>}
      />
    </>
  );
}
