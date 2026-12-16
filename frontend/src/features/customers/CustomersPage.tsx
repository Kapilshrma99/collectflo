import { Plus } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../../app/authContext';
import { ListTable, type Column } from '../../components/DataTable';
import { CheckFilter, FilterBar, SearchFilter } from '../../components/filters';
import { Button, PageHeader } from '../../components/ui';
import { formatMoney } from '../../lib/money';
import { useList } from '../../lib/query';
import type { Customer } from '../../lib/types';
import { useUrlState } from '../../lib/url';
import { CustomerFormModal } from './CustomerFormModal';

const columns: Column<Customer>[] = [
  {
    header: 'Customer',
    sortKey: 'name',
    render: (c) => (
      <>
        <Link className="link font-medium" to={`/customers/${c.id}`}>
          {c.name}
        </Link>
        {c.contact_name && <div className="text-xs text-muted">{c.contact_name}</div>}
      </>
    ),
  },
  { header: 'Phone', render: (c) => c.phone ?? '—' },
  { header: 'GSTIN', render: (c) => c.gstin ?? '—' },
  { header: 'Outstanding', numeric: true, sortKey: 'outstanding', render: (c) => formatMoney(c.outstanding) },
  { header: 'Overdue', numeric: true, sortKey: 'overdue', render: (c) => formatMoney(c.overdue) },
  { header: 'Disputed', numeric: true, render: (c) => formatMoney(c.disputed) },
];

export default function CustomersPage() {
  const { can } = useAuth();
  const url = useUrlState();
  const navigate = useNavigate();
  const [adding, setAdding] = useState(false);
  const query = useList<Customer>('/customers', {
    page: url.page,
    search: url.get('search'),
    sort: url.get('sort') || 'name',
    archived: url.get('archived') === 'true',
  });
  const canWrite = can('customers:write');

  return (
    <>
      <PageHeader
        title="Customers"
        actions={
          canWrite && (
            <Button variant="primary" onClick={() => setAdding(true)}>
              <Plus className="size-4" aria-hidden /> New customer
            </Button>
          )
        }
      />
      <FilterBar>
        <SearchFilter placeholder="Name, contact, phone or GSTIN" />
        <CheckFilter name="archived" label="Archived only" />
      </FilterBar>
      <ListTable
        caption="Customers"
        query={query}
        columns={columns}
        rowKey={(c) => c.id}
        defaultSort="name"
        empty={
          url.get('search') || url.get('archived') ? (
            <p>No customers match these filters.</p>
          ) : (
            <p>Add your first customer, or import invoices to create customers automatically.</p>
          )
        }
      />
      {adding && (
        <CustomerFormModal onClose={() => setAdding(false)} onSaved={(c) => navigate(`/customers/${c.id}`)} />
      )}
    </>
  );
}
