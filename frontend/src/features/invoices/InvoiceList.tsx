import { Link } from 'react-router-dom';
import { StatusBadge } from '../../components/Badge';
import { ListTable, type Column } from '../../components/DataTable';
import { CheckFilter, DateFilter, FilterBar, SearchFilter, SelectFilter } from '../../components/filters';
import { formatDate } from '../../lib/format';
import { INVOICE_STATUSES, options } from '../../lib/labels';
import { formatMoney } from '../../lib/money';
import { useList } from '../../lib/query';
import type { Invoice } from '../../lib/types';
import { useUrlState } from '../../lib/url';

const columns: Column<Invoice>[] = [
  {
    header: 'Invoice',
    sortKey: 'invoice_number',
    render: (i) => (
      <Link className="link font-medium" to={`/invoices/${i.id}`}>
        {i.invoice_number}
      </Link>
    ),
  },
  {
    header: 'Customer',
    sortKey: 'customer',
    render: (i) => (
      <Link className="link" to={`/customers/${i.customer_id}`}>
        {i.customer_name}
      </Link>
    ),
  },
  { header: 'Invoice date', sortKey: 'invoice_date', render: (i) => formatDate(i.invoice_date) },
  {
    header: 'Due date',
    sortKey: 'due_date',
    render: (i) => (
      <>
        <span className="whitespace-nowrap">{formatDate(i.due_date)}</span>
        {i.is_overdue && <div className="text-xs text-danger">{i.days_overdue} days overdue</div>}
      </>
    ),
  },
  { header: 'Total', numeric: true, sortKey: 'total_amount', render: (i) => formatMoney(i.total_amount) },
  { header: 'Balance', numeric: true, sortKey: 'balance', render: (i) => formatMoney(i.balance) },
  { header: 'Status', render: (i) => <StatusBadge status={i.status} /> },
];

export function InvoiceList({ customerId }: { customerId?: string }) {
  const url = useUrlState();
  const query = useList<Invoice>('/invoices', {
    page: url.page,
    sort: url.get('sort') || 'due_date',
    search: url.get('search'),
    status: url.get('status'),
    overdue: url.get('overdue'),
    open_only: url.get('open_only'),
    due_from: url.get('due_from'),
    due_to: url.get('due_to'),
    customer_id: customerId,
  });
  return (
    <>
      <FilterBar>
        <SearchFilter placeholder="Invoice number or customer" />
        <SelectFilter name="status" label="Status" options={options(INVOICE_STATUSES)} />
        <DateFilter name="due_from" label="Due from" />
        <DateFilter name="due_to" label="Due to" />
        <CheckFilter name="overdue" label="Overdue" />
        <CheckFilter name="open_only" label="With a balance" />
      </FilterBar>
      <ListTable
        caption="Invoices"
        query={query}
        columns={columns}
        rowKey={(i) => i.id}
        defaultSort="due_date"
        empty={<p>No invoices match. Create one, import a CSV file, or clear the filters.</p>}
      />
    </>
  );
}
