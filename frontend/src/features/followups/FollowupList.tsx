import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../app/authContext';
import { StatusBadge } from '../../components/Badge';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { ListTable, Table, type Column } from '../../components/DataTable';
import { CheckFilter, FilterBar, SearchFilter, SelectFilter } from '../../components/filters';
import { EmptyState, Loaded } from '../../components/states';
import { Button, Panel } from '../../components/ui';
import { api } from '../../lib/api';
import { formatDate } from '../../lib/format';
import { label, options } from '../../lib/labels';
import { useAction, useAll, useList } from '../../lib/query';
import type { Followup } from '../../lib/types';
import { useUrlState } from '../../lib/url';
import { CompleteFollowupModal, EditFollowupModal } from './FollowupModals';

type Dialog = { type: 'complete' | 'edit' | 'cancel'; row: Followup } | null;

function useFollowupColumns() {
  const { can } = useAuth();
  const [dialog, setDialog] = useState<Dialog>(null);
  const close = () => setDialog(null);
  const cancel = useAction((id: string) => api(`/followups/${id}/cancel`, { method: 'POST' }), {
    success: 'Follow-up cancelled',
    onDone: close,
  });

  const columns: Column<Followup>[] = [
    {
      header: 'Due',
      sortKey: 'due_on',
      render: (f) => (
        <>
          <span className="whitespace-nowrap">{formatDate(f.due_on)}</span>
          {f.is_overdue && (
            <div>
              <StatusBadge status="overdue" />
            </div>
          )}
        </>
      ),
    },
    {
      header: 'Customer',
      render: (f) => (
        <>
          <Link className="link" to={`/customers/${f.customer_id}`}>
            {f.customer_name}
          </Link>
          {f.customer_phone && <div className="text-xs text-muted">{f.customer_phone}</div>}
        </>
      ),
    },
    {
      header: 'Invoice',
      render: (f) =>
        f.invoice_id ? (
          <Link className="link" to={`/invoices/${f.invoice_id}`}>
            {f.invoice_number}
          </Link>
        ) : (
          '—'
        ),
    },
    { header: 'Channel', render: (f) => label(f.channel) },
    { header: 'Owner', render: (f) => f.assigned_name },
    {
      header: 'Notes and response',
      render: (f) => (
        <div className="max-w-xs whitespace-pre-line">
          {f.notes}
          {f.customer_response && <div className="text-muted">Customer: {f.customer_response}</div>}
          {!f.notes && !f.customer_response && '—'}
        </div>
      ),
    },
    { header: 'Status', render: (f) => <StatusBadge status={f.status} /> },
    {
      header: 'Actions',
      render: (f) =>
        f.status === 'open' && can('followups:write') ? (
          <div className="flex gap-1">
            <Button small variant="primary" onClick={() => setDialog({ type: 'complete', row: f })}>
              Complete
            </Button>
            <Button small onClick={() => setDialog({ type: 'edit', row: f })}>
              Edit
            </Button>
            <Button small variant="danger" onClick={() => setDialog({ type: 'cancel', row: f })}>
              Cancel
            </Button>
          </div>
        ) : null,
    },
  ];

  const dialogs = (
    <>
      {dialog?.type === 'complete' && <CompleteFollowupModal followup={dialog.row} onClose={close} />}
      {dialog?.type === 'edit' && <EditFollowupModal followup={dialog.row} onClose={close} />}
      {dialog?.type === 'cancel' && (
        <ConfirmDialog
          title="Cancel this follow-up?"
          confirmLabel="Cancel follow-up"
          danger
          busy={cancel.isPending}
          onClose={close}
          onConfirm={() => cancel.mutate(dialog.row.id)}
        >
          <p>
            {dialog.row.customer_name}, due {formatDate(dialog.row.due_on)}.
          </p>
        </ConfirmDialog>
      )}
    </>
  );
  return { columns, dialogs };
}

/** The API cannot filter follow-ups by invoice, so read all of the customer's and narrow here. */
function InvoiceFollowups({ customerId, invoiceId }: { customerId: string; invoiceId: string }) {
  const query = useAll<Followup>('/followups', { customer_id: customerId, sort: 'due_on' });
  const { columns, dialogs } = useFollowupColumns();
  return (
    <Panel flush>
      <Loaded query={query}>
        {(all) => {
          const rows = all.filter((f) => f.invoice_id === invoiceId);
          return rows.length === 0 ? (
            <EmptyState title="No follow-ups for this invoice" />
          ) : (
            <Table caption="Follow-ups" columns={columns} rows={rows} rowKey={(f) => f.id} />
          );
        }}
      </Loaded>
      {dialogs}
    </Panel>
  );
}

function PagedFollowups({ customerId }: { customerId?: string }) {
  const url = useUrlState();
  const { columns, dialogs } = useFollowupColumns();
  // The main page starts on my open work; a customer's tab shows everything.
  const scope = customerId ? 'all' : url.get('scope') || 'mine';
  const status = url.get('status') || (customerId ? 'any' : 'open');
  const query = useList<Followup>('/followups', {
    page: url.page,
    sort: url.get('sort') || 'due_on',
    search: url.get('search'),
    mine: scope === 'mine',
    status: status === 'any' ? undefined : status,
    overdue: url.get('overdue'),
    customer_id: customerId,
  });
  return (
    <>
      <FilterBar>
        {!customerId && (
          <>
            <SearchFilter placeholder="Customer or invoice number" />
            <SelectFilter
              name="scope"
              label="Assigned to"
              all={null}
              fallback="mine"
              options={[
                { value: 'mine', label: 'Me' },
                { value: 'all', label: 'Everyone' },
              ]}
            />
          </>
        )}
        <SelectFilter
          name="status"
          label="Status"
          all={null}
          fallback={customerId ? 'any' : 'open'}
          options={[{ value: 'any', label: 'All' }, ...options(['open', 'done', 'cancelled'])]}
        />
        <CheckFilter name="overdue" label="Overdue" />
      </FilterBar>
      <ListTable
        caption="Follow-ups"
        query={query}
        columns={columns}
        rowKey={(f) => f.id}
        defaultSort="due_on"
        empty={<p>Nothing to follow up with these filters.</p>}
      />
      {dialogs}
    </>
  );
}

export function FollowupList({ customerId, invoiceId }: { customerId?: string; invoiceId?: string }) {
  return customerId && invoiceId ? (
    <InvoiceFollowups customerId={customerId} invoiceId={invoiceId} />
  ) : (
    <PagedFollowups customerId={customerId} />
  );
}
