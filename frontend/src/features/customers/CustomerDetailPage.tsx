import { useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useAuth } from '../../app/authContext';
import { ActivityList } from '../../components/ActivityList';
import { StatusBadge } from '../../components/Badge';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { Loaded } from '../../components/states';
import { Tabs, type Tab } from '../../components/Tabs';
import { Button, ButtonLink, Details, PageHeader, Panel, Stat, StatStrip } from '../../components/ui';
import { api } from '../../lib/api';
import { formatMoney, toPaise } from '../../lib/money';
import { useAction, useItem } from '../../lib/query';
import type { Customer } from '../../lib/types';
import { AssistantTab } from '../ai/AssistantTab';
import { DisputeList } from '../disputes/DisputeList';
import { FollowupList } from '../followups/FollowupList';
import { InvoiceList } from '../invoices/InvoiceList';
import { PaymentList } from '../payments/PaymentList';
import { PromiseList } from '../promises/PromiseList';
import { CustomerFormModal } from './CustomerFormModal';

function Actions({ customer }: { customer: Customer }) {
  const navigate = useNavigate();
  const [dialog, setDialog] = useState<'edit' | 'delete' | null>(null);
  const remove = useAction(() => api<{ deleted: boolean }>(`/customers/${customer.id}`, { method: 'DELETE' }), {
    success: 'Customer removed from the active list',
    onDone: (result) => {
      setDialog(null);
      if (result.deleted) navigate('/customers', { replace: true });
    },
  });
  const restore = useAction(() => api(`/customers/${customer.id}/restore`, { method: 'POST' }), {
    success: 'Customer restored',
  });

  return (
    <>
      <Button onClick={() => setDialog('edit')}>Edit</Button>
      {customer.archived ? (
        <Button busy={restore.isPending} onClick={() => restore.mutate()}>
          Restore
        </Button>
      ) : (
        <Button variant="danger" onClick={() => setDialog('delete')}>
          Delete or archive
        </Button>
      )}
      {dialog === 'edit' && <CustomerFormModal customer={customer} onClose={() => setDialog(null)} />}
      {dialog === 'delete' && (
        <ConfirmDialog
          title={`Remove ${customer.name}?`}
          confirmLabel="Delete or archive"
          danger
          busy={remove.isPending}
          onClose={() => setDialog(null)}
          onConfirm={() => remove.mutate()}
        >
          <p>
            A customer with no history is deleted permanently. One with invoices, payments or follow-ups is
            archived, and only when nothing is outstanding.
          </p>
        </ConfirmDialog>
      )}
    </>
  );
}

export default function CustomerDetailPage() {
  const { id = '' } = useParams();
  const { can } = useAuth();
  const query = useItem<Customer>(`/customers/${id}`);

  return (
    <Loaded query={query} rows={8}>
      {(customer) => {
        const tabs: (Tab & { permission: string })[] = [
          {
            id: 'invoices',
            label: 'Invoices',
            permission: 'invoices:read',
            render: () => <InvoiceList customerId={id} />,
          },
          {
            id: 'payments',
            label: 'Payments',
            permission: 'payments:read',
            render: () => <PaymentList customerId={id} />,
          },
          {
            id: 'disputes',
            label: 'Disputes',
            permission: 'disputes:read',
            render: () => <DisputeList customerId={id} />,
          },
          {
            id: 'followups',
            label: 'Follow-ups',
            permission: 'followups:read',
            render: () => <FollowupList customerId={id} />,
          },
          {
            id: 'promises',
            label: 'Promises',
            permission: 'followups:read',
            render: () => <PromiseList customerId={id} />,
          },
          {
            id: 'assistant',
            label: 'Assistant',
            permission: 'ai:use',
            render: () => <AssistantTab key={id} customerId={id} />,
          },
          {
            id: 'history',
            label: 'History',
            permission: 'customers:read',
            render: () => <ActivityList entityType="customer" entityId={id} />,
          },
        ];
        const overLimit =
          customer.credit_limit !== null &&
          (toPaise(customer.outstanding) ?? 0) > (toPaise(customer.credit_limit) ?? 0);
        return (
          <>
            <PageHeader
              title={customer.name}
              meta={customer.archived && <StatusBadge status="archived" />}
              actions={
                <>
                  {can('payments:write') && (
                    <ButtonLink to={`/payments/new?customer=${customer.id}`}>Record payment</ButtonLink>
                  )}
                  {can('invoices:write') && !customer.archived && (
                    <ButtonLink to={`/invoices/new?customer=${customer.id}`}>New invoice</ButtonLink>
                  )}
                  {can('customers:write') && <Actions customer={customer} />}
                </>
              }
            />
            <div className="space-y-4">
              <StatStrip>
                <Stat label="Outstanding" value={formatMoney(customer.outstanding)} />
                <Stat label="Overdue" value={formatMoney(customer.overdue)} tone="danger" />
                <Stat label="Disputed" value={formatMoney(customer.disputed)} tone="warning" />
                <Stat
                  label="Credit limit"
                  value={formatMoney(customer.credit_limit)}
                  hint={overLimit ? 'Outstanding is above the limit' : undefined}
                />
              </StatStrip>
              <Panel>
                <Details
                  items={[
                    ['Contact person', customer.contact_name],
                    ['Phone', customer.phone],
                    ['Email', customer.email],
                    ['GSTIN', customer.gstin],
                    ['Payment terms', `${customer.payment_terms_days} days`],
                    ['Billing address', customer.billing_address],
                    ['Notes', customer.notes],
                  ]}
                />
              </Panel>
              <Tabs label="Customer records" tabs={tabs.filter((t) => can(t.permission))} />
            </div>
          </>
        );
      }}
    </Loaded>
  );
}
