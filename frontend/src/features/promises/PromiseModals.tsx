import { useState } from 'react';
import { z } from 'zod';
import { CustomerPicker } from '../../components/CustomerPicker';
import { Field } from '../../components/Field';
import { Modal } from '../../components/Modal';
import { FormModal, SchemaForm } from '../../components/SchemaForm';
import { EmptyState, Loaded } from '../../components/states';
import { inputClass } from '../../components/styles';
import { api } from '../../lib/api';
import { formatDate } from '../../lib/format';
import { label, options } from '../../lib/labels';
import { formatMoney } from '../../lib/money';
import { useMemberOptions, useToday } from '../../lib/org';
import { useAll } from '../../lib/query';
import type { Invoice, PaymentPromise } from '../../lib/types';
import { date, money, optional, wireMoney } from '../../lib/validation';
import { allowedStatuses } from './transitions';

const schema = z.object({ amount: money, promised_date: date, employee_id: z.string(), note: optional(2000) });

function PromiseFields({ invoice, onClose }: { invoice: Invoice; onClose: () => void }) {
  const members = useMemberOptions();
  const today = useToday();
  return (
    <SchemaForm
      key={invoice.id}
      schema={schema.refine((v) => v.promised_date >= today, {
        path: ['promised_date'],
        message: 'Cannot be in the past',
      })}
      defaults={{ amount: invoice.balance, promised_date: today, employee_id: '', note: '' }}
      fields={[
        { name: 'amount', label: 'Promised amount (₹)', type: 'money', required: true },
        { name: 'promised_date', label: 'Promised date', type: 'date', required: true },
        {
          name: 'employee_id',
          label: 'Owner',
          type: 'select',
          wide: true,
          options: [{ value: '', label: 'Me' }, ...members],
        },
        { name: 'note', label: 'Note', type: 'textarea' },
      ]}
      submitLabel="Record promise"
      success="Promise recorded"
      onDone={onClose}
      onCancel={onClose}
      onSubmit={(v) =>
        api('/promises', {
          method: 'POST',
          body: {
            invoice_id: invoice.id,
            amount: wireMoney(v.amount),
            promised_date: v.promised_date,
            employee_id: v.employee_id || null,
            note: v.note || null,
          },
        })
      }
    />
  );
}

function PickInvoice({ onClose }: { onClose: () => void }) {
  const [customerId, setCustomerId] = useState('');
  const [invoiceId, setInvoiceId] = useState('');
  const invoices = useAll<Invoice>(
    '/invoices',
    { customer_id: customerId, open_only: true, sort: 'due_date' },
    Boolean(customerId),
  );
  const invoice = invoices.data?.find((i) => i.id === invoiceId);
  return (
    <div className="space-y-3">
      <CustomerPicker
        value={customerId}
        onChange={(id) => {
          setCustomerId(id);
          setInvoiceId('');
        }}
      />
      {customerId && (
        <Loaded query={invoices} rows={2}>
          {(rows) =>
            rows.length === 0 ? (
              <EmptyState title="This customer has no open invoices" />
            ) : (
              <Field label="Invoice">
                {(control) => (
                  <select
                    {...control}
                    className={inputClass}
                    value={invoiceId}
                    onChange={(e) => setInvoiceId(e.target.value)}
                  >
                    <option value="">Choose an invoice</option>
                    {rows.map((i) => (
                      <option key={i.id} value={i.id}>
                        {i.invoice_number} · {formatMoney(i.balance)}
                      </option>
                    ))}
                  </select>
                )}
              </Field>
            )
          }
        </Loaded>
      )}
      {invoice && <PromiseFields key={invoice.id} invoice={invoice} onClose={onClose} />}
    </div>
  );
}

export function PromiseFormModal({ invoice, onClose }: { invoice?: Invoice; onClose: () => void }) {
  return (
    <Modal
      title={invoice ? `Record a promise on ${invoice.invoice_number}` : 'Record a payment promise'}
      onClose={onClose}
    >
      {invoice ? <PromiseFields invoice={invoice} onClose={onClose} /> : <PickInvoice onClose={onClose} />}
    </Modal>
  );
}

export function PromiseStatusModal({ promise, onClose }: { promise: PaymentPromise; onClose: () => void }) {
  const today = useToday();
  const statuses = allowedStatuses(promise, today);
  const intro = `${promise.customer_name} promised ${formatMoney(promise.amount)} by ${formatDate(
    promise.promised_date,
  )} on invoice ${promise.invoice_number}. Received since: ${formatMoney(
    promise.received_since_promise,
  )}. Currently ${label(promise.status).toLowerCase()}.`;
  if (statuses.length === 0)
    return (
      <Modal title="Decide promise" onClose={onClose}>
        <p>{intro}</p>
        <p className="mt-2 text-muted">
          No change is possible yet. Record the payment first, or wait for the promised date to pass.
        </p>
      </Modal>
    );
  return (
    <FormModal
      title="Decide promise"
      intro={intro}
      onClose={onClose}
      schema={z.object({ status: z.string(), note: optional(2000) })}
      columns={1}
      defaults={{ status: statuses[0] ?? '', note: promise.note ?? '' }}
      fields={[
        { name: 'status', label: 'Outcome', type: 'select', options: options(statuses) },
        { name: 'note', label: 'Note', type: 'textarea' },
      ]}
      submitLabel="Save outcome"
      success="Promise updated"
      onSubmit={(v) =>
        api(`/promises/${promise.id}/status`, {
          method: 'POST',
          body: { status: v.status, note: v.note || null },
        })
      }
    />
  );
}
