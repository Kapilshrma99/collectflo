import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { z } from 'zod';
import { useAuth } from '../../app/authContext';
import { ActivityList } from '../../components/ActivityList';
import { StatusBadge } from '../../components/Badge';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { Table } from '../../components/DataTable';
import { FormModal } from '../../components/SchemaForm';
import { EmptyState, Loaded } from '../../components/states';
import { Tabs, type Tab } from '../../components/Tabs';
import { Button, ButtonLink, Details, PageHeader, Panel, Stat, StatStrip } from '../../components/ui';
import { api } from '../../lib/api';
import { formatDate } from '../../lib/format';
import { ADJUSTMENT_KINDS, label, options } from '../../lib/labels';
import { formatMoney, toPaise } from '../../lib/money';
import { useAction, useItem } from '../../lib/query';
import type { InvoiceDetail } from '../../lib/types';
import { blanksToNull, money, optional, required, wireMoney } from '../../lib/validation';
import { DisputeFormModal } from '../disputes/DisputeFormModal';
import { DisputeList } from '../disputes/DisputeList';
import { FollowupList } from '../followups/FollowupList';
import { FollowupFormModal } from '../followups/FollowupModals';
import { PromiseList } from '../promises/PromiseList';
import { PromiseFormModal } from '../promises/PromiseModals';

type Adjustment = InvoiceDetail['adjustments'][number];
type Dialog = 'issue' | 'cancel' | 'adjust' | 'dispute' | 'promise' | 'followup' | null;

const adjustmentSchema = z.object({
  kind: z.string(),
  amount: money,
  reference: optional(64),
  note: optional(1000),
});

function Adjustments({ invoice }: { invoice: InvoiceDetail }) {
  const { can } = useAuth();
  const [reversing, setReversing] = useState<Adjustment | null>(null);
  return (
    <Panel flush>
      {invoice.adjustments.length === 0 ? (
        <EmptyState title="No adjustments">Credit notes, TDS and write-offs appear here.</EmptyState>
      ) : (
        <Table
          caption="Adjustments"
          rows={invoice.adjustments}
          rowKey={(a) => a.id}
          columns={[
            { header: 'Date', render: (a) => formatDate(a.created_at) },
            { header: 'Type', render: (a) => label(a.kind) },
            { header: 'Reference', render: (a) => a.reference ?? '—' },
            {
              header: 'Note',
              render: (a) => (
                <>
                  {a.note ?? '—'}
                  {a.reversed_at && (
                    <div className="text-xs text-muted">Reversal reason: {a.reversal_reason}</div>
                  )}
                </>
              ),
            },
            { header: 'Amount', numeric: true, render: (a) => formatMoney(a.amount) },
            {
              header: 'State',
              render: (a) =>
                a.reversed_at ? (
                  <StatusBadge status="reversed" />
                ) : can('adjustments:write') ? (
                  <Button small variant="danger" onClick={() => setReversing(a)}>
                    Reverse
                  </Button>
                ) : (
                  <StatusBadge status="active" />
                ),
            },
          ]}
        />
      )}
      {reversing && (
        <FormModal
          title={`Reverse ${label(reversing.kind).toLowerCase()} of ${formatMoney(reversing.amount)}?`}
          intro={`The amount returns to the balance of invoice ${invoice.invoice_number}.`}
          onClose={() => setReversing(null)}
          schema={z.object({ reason: required(300) })}
          defaults={{ reason: '' }}
          columns={1}
          fields={[{ name: 'reason', label: 'Reason', required: true }]}
          submitLabel="Reverse adjustment"
          danger
          success="Adjustment reversed"
          onSubmit={(body) =>
            api(`/invoices/${invoice.id}/adjustments/${reversing.id}/reverse`, { method: 'POST', body })
          }
        />
      )}
    </Panel>
  );
}

function InvoiceView({ invoice }: { invoice: InvoiceDetail }) {
  const { can } = useAuth();
  const [dialog, setDialog] = useState<Dialog>(null);
  const close = () => setDialog(null);
  const issued = invoice.lifecycle === 'issued';
  const open = issued && (toPaise(invoice.balance) ?? 0) > 0;

  const issue = useAction(() => api(`/invoices/${invoice.id}/issue`, { method: 'POST' }), {
    success: 'Invoice issued',
    onDone: close,
  });
  const cancel = useAction(() => api(`/invoices/${invoice.id}/cancel`, { method: 'POST' }), {
    success: 'Invoice cancelled',
    onDone: close,
  });

  const tabs: (Tab & { permission: string })[] = [
    {
      id: 'items',
      label: 'Items',
      permission: 'invoices:read',
      render: () => (
        <Panel flush>
          {invoice.items.length === 0 ? (
            <EmptyState title="No line items">This invoice was recorded with a total only.</EmptyState>
          ) : (
            <Table
              caption="Line items"
              rows={invoice.items}
              rowKey={(_, i) => String(i)}
              columns={[
                { header: 'Description', render: (i) => i.description },
                { header: 'Quantity', numeric: true, render: (i) => Number(i.quantity) },
                { header: 'Unit price', numeric: true, render: (i) => formatMoney(i.unit_price) },
                { header: 'Amount', numeric: true, render: (i) => formatMoney(i.line_total) },
              ]}
            />
          )}
        </Panel>
      ),
    },
    {
      id: 'payments',
      label: 'Payments',
      permission: 'invoices:read',
      render: () => (
        <Panel flush>
          {invoice.payments.length === 0 ? (
            <EmptyState title="No payments against this invoice" />
          ) : (
            <Table
              caption="Payments applied"
              rows={invoice.payments}
              rowKey={(p) => p.payment_id}
              columns={[
                {
                  header: 'Received',
                  render: (p) =>
                    can('payments:read') ? (
                      <Link className="link" to={`/payments?payment=${p.payment_id}`}>
                        {formatDate(p.received_on)}
                      </Link>
                    ) : (
                      formatDate(p.received_on)
                    ),
                },
                { header: 'Method', render: (p) => label(p.method) },
                { header: 'Reference', render: (p) => p.reference ?? '—' },
                { header: 'Applied', numeric: true, render: (p) => formatMoney(p.amount) },
                {
                  header: 'State',
                  render: (p) => <StatusBadge status={p.reversed_at ? 'reversed' : 'active'} />,
                },
              ]}
            />
          )}
        </Panel>
      ),
    },
    {
      id: 'adjustments',
      label: 'Adjustments',
      permission: 'invoices:read',
      render: () => <Adjustments invoice={invoice} />,
    },
    {
      id: 'disputes',
      label: 'Disputes',
      permission: 'disputes:read',
      render: () => <DisputeList invoiceId={invoice.id} />,
    },
    {
      id: 'promises',
      label: 'Promises',
      permission: 'followups:read',
      render: () => <PromiseList invoiceId={invoice.id} />,
    },
    {
      id: 'followups',
      label: 'Follow-ups',
      permission: 'followups:read',
      render: () => <FollowupList customerId={invoice.customer_id} invoiceId={invoice.id} />,
    },
    {
      id: 'history',
      label: 'History',
      permission: 'invoices:read',
      render: () => <ActivityList entityType="invoice" entityId={invoice.id} />,
    },
  ];

  return (
    <>
      <PageHeader
        title={`Invoice ${invoice.invoice_number}`}
        meta={
          <>
            <StatusBadge status={invoice.status} />
            {invoice.is_overdue && invoice.status !== 'overdue' && <StatusBadge status="overdue" />}
            <Link className="link" to={`/customers/${invoice.customer_id}`}>
              {invoice.customer_name}
            </Link>
          </>
        }
        actions={
          <>
            {can('invoices:write') && invoice.lifecycle !== 'cancelled' && (
              <ButtonLink to={`/invoices/${invoice.id}/edit`}>Edit</ButtonLink>
            )}
            {can('invoices:write') && invoice.lifecycle === 'draft' && (
              <Button variant="primary" onClick={() => setDialog('issue')}>
                Issue
              </Button>
            )}
            {can('payments:write') && open && (
              <ButtonLink
                variant="primary"
                to={`/payments/new?customer=${invoice.customer_id}&invoice=${invoice.id}`}
              >
                Record payment
              </ButtonLink>
            )}
            {can('adjustments:write') && open && (
              <Button onClick={() => setDialog('adjust')}>Add adjustment</Button>
            )}
            {can('disputes:write') && open && (
              <Button onClick={() => setDialog('dispute')}>Raise dispute</Button>
            )}
            {can('followups:write') && open && (
              <Button onClick={() => setDialog('promise')}>Record promise</Button>
            )}
            {can('followups:write') && (
              <Button onClick={() => setDialog('followup')}>Schedule follow-up</Button>
            )}
            {can('invoices:write') && invoice.lifecycle !== 'cancelled' && (
              <Button variant="danger" onClick={() => setDialog('cancel')}>
                Cancel invoice
              </Button>
            )}
          </>
        }
      />
      <div className="space-y-4">
        <StatStrip>
          <Stat label="Total" value={formatMoney(invoice.total_amount)} />
          <Stat label="Paid" value={formatMoney(invoice.amount_paid)} />
          <Stat label="Adjusted" value={formatMoney(invoice.amount_adjusted)} />
          <Stat label="Balance" value={formatMoney(invoice.balance)} />
          <Stat label="Disputed" value={formatMoney(invoice.disputed_amount)} tone="warning" />
          <Stat label="Collectible now" value={formatMoney(invoice.collectible_amount)} />
        </StatStrip>
        <Panel>
          <Details
            items={[
              ['Invoice date', formatDate(invoice.invoice_date)],
              [
                'Due date',
                `${formatDate(invoice.due_date)}${invoice.is_overdue ? ` (${invoice.days_overdue} days overdue)` : ''}`,
              ],
              ['Notes', invoice.notes],
            ]}
          />
        </Panel>
        <Tabs label="Invoice records" tabs={tabs.filter((t) => can(t.permission))} />
      </div>

      {dialog === 'issue' && (
        <ConfirmDialog
          title={`Issue invoice ${invoice.invoice_number}?`}
          confirmLabel="Issue invoice"
          busy={issue.isPending}
          onClose={close}
          onConfirm={() => issue.mutate()}
        >
          <p>{formatMoney(invoice.total_amount)} will count as outstanding.</p>
        </ConfirmDialog>
      )}
      {dialog === 'cancel' && (
        <ConfirmDialog
          title={`Cancel invoice ${invoice.invoice_number}?`}
          confirmLabel="Cancel this invoice"
          danger
          busy={cancel.isPending}
          onClose={close}
          onConfirm={() => cancel.mutate()}
        >
          <p>
            {formatMoney(invoice.total_amount)} for {invoice.customer_name} will no longer be owed. This cannot
            be undone.
          </p>
        </ConfirmDialog>
      )}
      {dialog === 'adjust' && (
        <FormModal
          title={`Add adjustment to ${invoice.invoice_number}`}
          intro={`Balance ${formatMoney(invoice.balance)}. An adjustment reduces it without recording money.`}
          onClose={close}
          schema={adjustmentSchema}
          defaults={{ kind: 'credit_note', amount: '', reference: '', note: '' }}
          fields={[
            { name: 'kind', label: 'Type', type: 'select', options: options(ADJUSTMENT_KINDS) },
            { name: 'amount', label: 'Amount (₹)', type: 'money', required: true },
            { name: 'reference', label: 'Reference', wide: true },
            { name: 'note', label: 'Note', type: 'textarea' },
          ]}
          submitLabel="Add adjustment"
          success="Adjustment added"
          onSubmit={(values) =>
            api(`/invoices/${invoice.id}/adjustments`, {
              method: 'POST',
              body: blanksToNull({ ...values, amount: wireMoney(values.amount) }),
            })
          }
        />
      )}
      {dialog === 'dispute' && <DisputeFormModal invoice={invoice} onClose={close} />}
      {dialog === 'promise' && <PromiseFormModal invoice={invoice} onClose={close} />}
      {dialog === 'followup' && (
        <FollowupFormModal customerId={invoice.customer_id} invoiceId={invoice.id} onClose={close} />
      )}
    </>
  );
}

export default function InvoiceDetailPage() {
  const { id = '' } = useParams();
  const query = useItem<InvoiceDetail>(`/invoices/${id}`);
  return (
    <Loaded query={query} rows={8}>
      {(invoice) => <InvoiceView key={invoice.id} invoice={invoice} />}
    </Loaded>
  );
}
