import { useState } from 'react';
import { z } from 'zod';
import { CustomerPicker } from '../../components/CustomerPicker';
import { Modal } from '../../components/Modal';
import { FormModal, SchemaForm, type FieldSpec } from '../../components/SchemaForm';
import { Loaded } from '../../components/states';
import { api, ApiError } from '../../lib/api';
import { formatDate } from '../../lib/format';
import { CHANNELS, options } from '../../lib/labels';
import { formatMoney } from '../../lib/money';
import { useMemberOptions, useToday } from '../../lib/org';
import { useAll } from '../../lib/query';
import type { Followup, Invoice } from '../../lib/types';
import { date, money, optional, optionalDate, wireMoney } from '../../lib/validation';

const channelField: FieldSpec = { name: 'channel', label: 'Channel', type: 'select', options: options(CHANNELS) };

const invoiceOptions = (rows: Invoice[], none: string) => [
  { value: '', label: none },
  ...rows.map((i) => ({ value: i.id, label: `${i.invoice_number} · ${formatMoney(i.balance)}` })),
];

const createSchema = z.object({
  invoice_id: z.string(),
  assigned_to: z.string(),
  due_on: date,
  channel: z.string(),
  notes: optional(4000),
});

/** New follow-up; asks for the customer first when none is given. */
export function FollowupFormModal({
  customerId: fixed,
  invoiceId = '',
  onClose,
}: {
  customerId?: string;
  invoiceId?: string;
  onClose: () => void;
}) {
  const [picked, setPicked] = useState('');
  const customerId = fixed ?? picked;
  const members = useMemberOptions();
  const today = useToday();
  const invoices = useAll<Invoice>(
    '/invoices',
    { customer_id: customerId, open_only: true },
    Boolean(customerId),
  );
  return (
    <Modal title="Schedule a follow-up" onClose={onClose}>
      <div className="space-y-3">
        {!fixed && <CustomerPicker value={picked} onChange={setPicked} />}
        {customerId && (
          <Loaded query={invoices} rows={3}>
            {(rows) => (
              <SchemaForm
                key={customerId}
                schema={createSchema}
                defaults={{
                  invoice_id: rows.some((i) => i.id === invoiceId) ? invoiceId : '',
                  assigned_to: '',
                  due_on: today,
                  channel: 'phone',
                  notes: '',
                }}
                fields={[
                  {
                    name: 'invoice_id',
                    label: 'Invoice',
                    type: 'select',
                    wide: true,
                    options: invoiceOptions(rows, 'Whole account'),
                  },
                  { name: 'due_on', label: 'Due on', type: 'date', required: true },
                  channelField,
                  {
                    name: 'assigned_to',
                    label: 'Assign to',
                    type: 'select',
                    wide: true,
                    options: [{ value: '', label: 'Me' }, ...members],
                  },
                  { name: 'notes', label: 'Notes', type: 'textarea' },
                ]}
                submitLabel="Schedule"
                success="Follow-up scheduled"
                onDone={onClose}
                onCancel={onClose}
                onSubmit={(v) =>
                  api('/followups', {
                    method: 'POST',
                    body: {
                      customer_id: customerId,
                      invoice_id: v.invoice_id || null,
                      assigned_to: v.assigned_to || null,
                      due_on: v.due_on,
                      channel: v.channel,
                      notes: v.notes || null,
                    },
                  })
                }
              />
            )}
          </Loaded>
        )}
      </div>
    </Modal>
  );
}

export function EditFollowupModal({ followup, onClose }: { followup: Followup; onClose: () => void }) {
  const members = useMemberOptions();
  const known = members.some((m) => m.value === followup.assigned_to);
  return (
    <FormModal
      title={`Edit follow-up for ${followup.customer_name}`}
      onClose={onClose}
      schema={z.object({ assigned_to: z.string(), due_on: date, channel: z.string(), notes: optional(4000) })}
      defaults={{
        assigned_to: followup.assigned_to,
        due_on: followup.due_on,
        channel: followup.channel,
        notes: followup.notes ?? '',
      }}
      fields={[
        { name: 'due_on', label: 'Due on', type: 'date' },
        channelField,
        {
          name: 'assigned_to',
          label: 'Assigned to',
          type: 'select',
          wide: true,
          options: known
            ? members
            : [{ value: followup.assigned_to, label: followup.assigned_name }, ...members],
        },
        { name: 'notes', label: 'Notes', type: 'textarea' },
      ]}
      submitLabel="Save changes"
      success="Follow-up saved"
      onSubmit={(v) =>
        api(`/followups/${followup.id}`, { method: 'PATCH', body: { ...v, notes: v.notes || null } })
      }
    />
  );
}

const completeSchema = z
  .object({
    customer_response: optional(4000),
    notes: optional(4000),
    with_promise: z.boolean(),
    promise_invoice: z.string(),
    promise_amount: z.string(),
    promise_date: z.string(),
    next_followup_on: optionalDate,
    next_channel: z.string(),
  })
  .superRefine((v, ctx) => {
    if (!v.with_promise) return;
    const issue = (path: string, message: string) => ctx.addIssue({ code: 'custom', path: [path], message });
    if (!v.promise_invoice) issue('promise_invoice', 'Choose an invoice');
    if (!money.safeParse(v.promise_amount).success) issue('promise_amount', 'Enter an amount above zero');
    if (!v.promise_date) issue('promise_date', 'Choose a date');
  });

export function CompleteFollowupModal({ followup, onClose }: { followup: Followup; onClose: () => void }) {
  const today = useToday();
  const invoices = useAll<Invoice>('/invoices', { customer_id: followup.customer_id, open_only: true });
  const promised = (v: Record<string, unknown>) => v.with_promise === true;
  return (
    <Modal title={`Complete follow-up: ${followup.customer_name}`} onClose={onClose}>
      <p className="mb-3 text-muted">
        Due {formatDate(followup.due_on)}
        {followup.invoice_number ? ` · Invoice ${followup.invoice_number}` : ''}
      </p>
      <Loaded query={invoices} rows={3}>
        {(rows) => (
          <SchemaForm
            schema={completeSchema}
            defaults={{
              customer_response: followup.customer_response ?? '',
              notes: followup.notes ?? '',
              with_promise: false as boolean,
              promise_invoice: rows.some((i) => i.id === followup.invoice_id)
                ? (followup.invoice_id ?? '')
                : '',
              promise_amount: '',
              promise_date: '',
              next_followup_on: '',
              next_channel: followup.channel,
            }}
            fields={[
              { name: 'customer_response', label: 'Customer response', type: 'textarea' },
              { name: 'notes', label: 'Notes', type: 'textarea' },
              ...(rows.length
                ? [{ name: 'with_promise', label: 'The customer promised a payment', type: 'checkbox' as const }]
                : []),
              {
                name: 'promise_invoice',
                label: 'Promised against invoice',
                type: 'select',
                wide: true,
                show: promised,
                options: invoiceOptions(rows, 'Choose an invoice'),
              },
              { name: 'promise_amount', label: 'Promised amount (₹)', type: 'money', show: promised },
              { name: 'promise_date', label: 'Promised date', type: 'date', show: promised },
              { name: 'next_followup_on', label: 'Next follow-up on (optional)', type: 'date' },
              {
                ...channelField,
                name: 'next_channel',
                label: 'Next channel',
                show: (v) => Boolean(v.next_followup_on),
              },
            ]}
            submitLabel="Mark complete"
            success="Follow-up completed"
            onDone={onClose}
            onCancel={onClose}
            onSubmit={async (v) => {
              if (v.next_followup_on && v.next_followup_on < today)
                throw new ApiError(422, 'invalid', 'Please correct the highlighted fields.', [
                  { field: 'next_followup_on', message: 'Cannot be in the past' },
                ]);
              await api(`/followups/${followup.id}/complete`, {
                method: 'POST',
                body: {
                  notes: v.notes || null,
                  customer_response: v.customer_response || null,
                  next_followup_on: v.next_followup_on || null,
                  next_channel: v.next_followup_on ? v.next_channel : null,
                  promise: v.with_promise
                    ? {
                        invoice_id: v.promise_invoice,
                        amount: wireMoney(v.promise_amount),
                        promised_date: v.promise_date,
                      }
                    : null,
                },
              });
            }}
          />
        )}
      </Loaded>
    </Modal>
  );
}
