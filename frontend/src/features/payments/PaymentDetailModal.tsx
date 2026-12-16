import { useState } from 'react';
import { Link } from 'react-router-dom';
import { z } from 'zod';
import { useAuth } from '../../app/authContext';
import { ActivityList } from '../../components/ActivityList';
import { StatusBadge } from '../../components/Badge';
import { Table } from '../../components/DataTable';
import { Modal } from '../../components/Modal';
import { FormModal } from '../../components/SchemaForm';
import { EmptyState, Loaded } from '../../components/states';
import { Button, Details } from '../../components/ui';
import { api } from '../../lib/api';
import { formatDate, formatDateTime } from '../../lib/format';
import { label } from '../../lib/labels';
import { formatMoney, toPaise } from '../../lib/money';
import { useAction, useAll, useItem } from '../../lib/query';
import type { Invoice, Payment } from '../../lib/types';
import { required } from '../../lib/validation';
import { checkAllocations, type Allocations } from './allocation';
import { AllocationEditor } from './AllocationEditor';

function AllocateAdvance({ payment, onClose }: { payment: Payment; onClose: () => void }) {
  const [values, setValues] = useState<Allocations>({});
  const open = useAll<Invoice>('/invoices', {
    customer_id: payment.customer_id,
    open_only: true,
    sort: 'due_date',
  });
  const available = toPaise(payment.unallocated_amount) ?? 0;
  const check = checkAllocations(open.data ?? [], values, available);
  const allocate = useAction(
    () => api(`/payments/${payment.id}/allocations`, { method: 'POST', body: { allocations: check.rows } }),
    { success: 'Advance allocated', onDone: onClose },
  );
  return (
    <Modal title={`Allocate ${formatMoney(payment.unallocated_amount)} advance`} onClose={onClose} wide>
      <Loaded query={open}>
        {(invoices) =>
          invoices.length === 0 ? (
            <EmptyState title="This customer has no open invoices" />
          ) : (
            <AllocationEditor invoices={invoices} values={values} onChange={setValues} available={available} />
          )
        }
      </Loaded>
      <div className="mt-3 flex justify-end gap-2">
        <Button onClick={onClose}>Cancel</Button>
        <Button
          variant="primary"
          busy={allocate.isPending}
          disabled={!check.valid || check.rows.length === 0}
          onClick={() => allocate.mutate()}
        >
          Save allocation
        </Button>
      </div>
    </Modal>
  );
}

export function PaymentDetailModal({ id, onClose }: { id: string; onClose: () => void }) {
  const { can } = useAuth();
  const query = useItem<Payment>(`/payments/${id}`);
  const [action, setAction] = useState<'allocate' | 'reverse' | null>(null);
  return (
    <Modal title="Payment" onClose={onClose} wide>
      <Loaded query={query}>
        {(payment) => (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-lg font-semibold tabular-nums">
                {formatMoney(payment.amount)}{' '}
                <StatusBadge status={payment.reversed_at ? 'reversed' : 'active'} />
              </p>
              <div className="flex gap-2">
                {can('payments:write') &&
                  !payment.reversed_at &&
                  (toPaise(payment.unallocated_amount) ?? 0) > 0 && (
                    <Button onClick={() => setAction('allocate')}>Allocate advance</Button>
                  )}
                {can('payments:reverse') && !payment.reversed_at && (
                  <Button variant="danger" onClick={() => setAction('reverse')}>
                    Reverse payment
                  </Button>
                )}
              </div>
            </div>
            <Details
              items={[
                [
                  'Customer',
                  <Link key="c" className="link" to={`/customers/${payment.customer_id}`}>
                    {payment.customer_name}
                  </Link>,
                ],
                ['Received on', formatDate(payment.received_on)],
                ['Method', label(payment.method)],
                ['Reference', payment.reference],
                ['Allocated', formatMoney(payment.allocated_amount)],
                ['Unallocated', formatMoney(payment.unallocated_amount)],
                ['Notes', payment.notes],
                ['Reversed', payment.reversed_at ? formatDateTime(payment.reversed_at) : null],
                ['Reversal reason', payment.reversal_reason],
              ]}
            />
            {payment.allocations.length === 0 ? (
              <EmptyState title="Not applied to any invoice" />
            ) : (
              <Table
                caption="Allocations"
                rows={payment.allocations}
                rowKey={(a) => a.invoice_id}
                columns={[
                  {
                    header: 'Invoice',
                    render: (a) => (
                      <Link className="link" to={`/invoices/${a.invoice_id}`}>
                        {a.invoice_number}
                      </Link>
                    ),
                  },
                  { header: 'Amount', numeric: true, render: (a) => formatMoney(a.amount) },
                ]}
              />
            )}
            <ActivityList entityType="payment" entityId={payment.id} />
            {action === 'allocate' && <AllocateAdvance payment={payment} onClose={() => setAction(null)} />}
            {action === 'reverse' && (
              <FormModal
                title={`Reverse ${formatMoney(payment.amount)} from ${payment.customer_name}?`}
                intro="Invoice balances it paid become outstanding again. The record is kept and this cannot be undone."
                onClose={() => setAction(null)}
                schema={z.object({ reason: required(300) })}
                defaults={{ reason: '' }}
                columns={1}
                fields={[{ name: 'reason', label: 'Reason (for example, cheque bounced)', required: true }]}
                submitLabel="Reverse payment"
                danger
                success="Payment reversed"
                onSubmit={(body) => api(`/payments/${payment.id}/reverse`, { method: 'POST', body })}
              />
            )}
          </div>
        )}
      </Loaded>
    </Modal>
  );
}
