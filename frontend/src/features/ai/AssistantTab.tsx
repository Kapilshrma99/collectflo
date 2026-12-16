import { Copy } from 'lucide-react';
import { useState } from 'react';
import { z } from 'zod';
import { useAuth } from '../../app/authContext';
import { StatusBadge } from '../../components/Badge';
import { Field } from '../../components/Field';
import { SchemaForm, type FieldSpec } from '../../components/SchemaForm';
import { Loaded } from '../../components/states';
import { inputClass } from '../../components/styles';
import { useToast } from '../../components/toastContext';
import { Button, Details, Panel } from '../../components/ui';
import { api } from '../../lib/api';
import { copyText } from '../../lib/clipboard';
import { formatDate, formatDateTime } from '../../lib/format';
import { DISPUTE_CATEGORIES, label, options } from '../../lib/labels';
import { formatMoney } from '../../lib/money';
import { useAction, useAll, useItem } from '../../lib/query';
import type { Classification, Invoice } from '../../lib/types';
import { date, money, required, wireMoney } from '../../lib/validation';

const invoiceLabel = (i: Invoice) => `${i.invoice_number} · ${formatMoney(i.balance)}`;

function Summary({ customerId }: { customerId: string }) {
  const summary = useAction(() =>
    api<{ summary: string; suggested_next_step: string; source: string }>(
      `/ai/customers/${customerId}/summary`,
      { method: 'POST' },
    ),
  );
  return (
    <Panel
      title="Account summary"
      actions={
        <Button small busy={summary.isPending} onClick={() => summary.mutate()}>
          {summary.data ? 'Refresh summary' : 'Summarise account'}
        </Button>
      }
    >
      {summary.data ? (
        <div className="space-y-2">
          <p>{summary.data.summary}</p>
          <p>
            <strong>Suggested next step:</strong> {summary.data.suggested_next_step}
          </p>
          <p className="text-xs text-muted">
            {summary.data.source === 'ai'
              ? 'Written by AI from your records.'
              : 'Built from your records by fixed rules.'}{' '}
            Check before acting.
          </p>
        </div>
      ) : (
        <p className="text-muted">A short picture of what is owed and what to do next.</p>
      )}
    </Panel>
  );
}

function Draft({ customerId, invoices }: { customerId: string; invoices: Invoice[] }) {
  const toast = useToast();
  const [invoiceId, setInvoiceId] = useState('');
  const [tone, setTone] = useState('polite');
  const [text, setText] = useState('');
  const [source, setSource] = useState('');
  const draft = useAction(
    () =>
      api<{ message: string; source: string }>('/ai/draft-message', {
        method: 'POST',
        body: { customer_id: customerId, invoice_id: invoiceId || null, tone },
      }),
    {
      onDone: (result) => {
        setText(result.message);
        setSource(result.source);
      },
    },
  );
  return (
    <Panel title="Draft a payment reminder">
      <div className="flex flex-wrap items-end gap-3">
        <Field label="About" className="w-64">
          {(c) => (
            <select {...c} className={inputClass} value={invoiceId} onChange={(e) => setInvoiceId(e.target.value)}>
              <option value="">All open invoices</option>
              {invoices.map((i) => (
                <option key={i.id} value={i.id}>
                  {invoiceLabel(i)}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field label="Tone" className="w-32">
          {(c) => (
            <select {...c} className={inputClass} value={tone} onChange={(e) => setTone(e.target.value)}>
              {options(['polite', 'firm', 'final']).map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Button variant="primary" busy={draft.isPending} onClick={() => draft.mutate()}>
          Generate draft
        </Button>
      </div>
      {text !== '' && (
        <div className="mt-3 space-y-2">
          <Field label="Message (edit before sending)">
            {(c) => (
              <textarea
                {...c}
                rows={10}
                className={`${inputClass} h-auto py-1`}
                value={text}
                onChange={(e) => setText(e.target.value)}
              />
            )}
          </Field>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs text-muted">
              {source === 'ai' ? 'Drafted by AI.' : 'Standard template.'} CollectFlow does not send messages.
            </p>
            <Button
              onClick={() =>
                void copyText(text).then((ok) =>
                  ok
                    ? toast.success('Message copied')
                    : toast.error('Copy failed. Select the text and copy it.'),
                )
              }
            >
              <Copy className="size-4" aria-hidden /> Copy message
            </Button>
          </div>
        </div>
      )}
    </Panel>
  );
}

const confirmSchema = z
  .object({
    record_dispute: z.boolean(),
    category: z.string(),
    disputed_amount: z.string(),
    explanation: z.string(),
    record_promise: z.boolean(),
    amount: z.string(),
    promised_date: z.string(),
  })
  .superRefine((v, ctx) => {
    const check = (ok: boolean, path: string, message: string) => {
      if (!ok) ctx.addIssue({ code: 'custom', path: [path], message });
    };
    if (v.record_dispute) {
      check(money.safeParse(v.disputed_amount).success, 'disputed_amount', 'Enter an amount above zero');
      check(required(4000).safeParse(v.explanation).success, 'explanation', 'Required');
    }
    if (v.record_promise) {
      check(money.safeParse(v.amount).success, 'amount', 'Enter an amount above zero');
      check(date.safeParse(v.promised_date).success, 'promised_date', 'Choose a date');
    }
  });

/** The model's figure is only a starting value in an editable field. */
function suggestedAmount(value: string | null) {
  return value && /^\d+(\.\d{1,2})?$/.test(value) ? value : '';
}

function Suggestion({ item, invoices }: { item: Classification; invoices: Invoice[] }) {
  const { can } = useAuth();
  const { output } = item;
  const invoice = invoices.find((i) => i.id === item.invoice_id);
  const mayDispute = Boolean(item.invoice_id) && can('disputes:write');
  const mayPromise = Boolean(item.invoice_id) && can('followups:write');
  const reject = useAction(() => api(`/ai/classifications/${item.id}/reject`, { method: 'POST' }), {
    success: 'Suggestion rejected',
  });
  const dispute = (v: Record<string, unknown>) => v.record_dispute === true;
  const promise = (v: Record<string, unknown>) => v.record_promise === true;
  const fields: FieldSpec[] = [];
  if (mayDispute)
    fields.push(
      { name: 'record_dispute', label: 'Record a dispute', type: 'checkbox' },
      {
        name: 'category',
        label: 'Category',
        type: 'select',
        options: options(DISPUTE_CATEGORIES),
        show: dispute,
      },
      { name: 'disputed_amount', label: 'Disputed amount (₹)', type: 'money', show: dispute },
      { name: 'explanation', label: 'Explanation', type: 'textarea', show: dispute },
    );
  if (mayPromise)
    fields.push(
      { name: 'record_promise', label: 'Record a payment promise', type: 'checkbox' },
      { name: 'amount', label: 'Promised amount (₹)', type: 'money', show: promise },
      { name: 'promised_date', label: 'Promised date', type: 'date', show: promise },
    );

  return (
    <li className="space-y-3 rounded border border-border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <strong>{label(output.category)}</strong>
        <StatusBadge status={item.status} />
        <span className={item.low_confidence ? 'text-warning' : 'text-muted'}>
          Confidence {Math.round(output.confidence * 100)}%
          {item.low_confidence ? ' (low, check carefully)' : ''}
        </span>
        <span className="text-xs text-muted">{formatDateTime(item.created_at)}</span>
      </div>
      <blockquote className="border-l-2 border-border pl-2 whitespace-pre-line text-muted">
        {item.input_text}
      </blockquote>
      <Details
        items={[
          ['Summary', output.summary],
          ['Suggested action', output.suggested_action],
          ['Payment status', label(output.payment_status)],
          ['Invoice', invoice?.invoice_number],
          ['Promised amount', output.promised_amount && formatMoney(output.promised_amount)],
          ['Promised date', output.promised_date && formatDate(output.promised_date)],
          ['Dispute category', output.dispute_category && label(output.dispute_category)],
          ['Claimed received quantity', output.claimed_received_quantity],
          ['Invoiced quantity mentioned', output.claimed_invoice_quantity],
        ]}
      />
      {item.warnings.map((warning) => (
        <p key={warning} className="text-warning">
          Warning: {warning}
        </p>
      ))}
      {item.status === 'pending' && (
        <>
          {!item.invoice_id && (
            <p className="text-muted">
              No invoice was chosen, so no dispute or promise can be recorded from this.
            </p>
          )}
          <SchemaForm
            schema={confirmSchema}
            columns={1}
            defaults={{
              record_dispute: mayDispute && output.category === 'dispute',
              category: output.dispute_category ?? 'other',
              disputed_amount: '',
              explanation: output.summary,
              record_promise: mayPromise && output.category === 'payment_promise',
              amount: suggestedAmount(output.promised_amount),
              promised_date: output.promised_date ?? '',
            }}
            fields={fields}
            submitLabel="Confirm suggestion"
            success="Confirmed"
            onSubmit={(v) =>
              api(`/ai/classifications/${item.id}/confirm`, {
                method: 'POST',
                body: {
                  dispute:
                    mayDispute && v.record_dispute
                      ? {
                          category: v.category,
                          disputed_amount: wireMoney(v.disputed_amount),
                          explanation: v.explanation,
                        }
                      : null,
                  promise:
                    mayPromise && v.record_promise
                      ? { amount: wireMoney(v.amount), promised_date: v.promised_date }
                      : null,
                },
              })
            }
            footer={
              <Button variant="danger" busy={reject.isPending} onClick={() => reject.mutate()}>
                Reject suggestion
              </Button>
            }
          />
        </>
      )}
    </li>
  );
}

const classifySchema = z.object({
  invoice_id: z.string(),
  message: z.string().trim().min(3, 'Paste the customer reply').max(4000, 'At most 4000 characters'),
});

function Classify({ customerId, invoices }: { customerId: string; invoices: Invoice[] }) {
  const status = useItem<{ enabled: boolean }>('/ai/status');
  const history = useItem<Classification[]>('/ai/classifications', { customer_id: customerId });
  return (
    <Panel title="Classify a customer reply">
      <Loaded query={status} rows={2}>
        {({ enabled }) =>
          enabled ? (
            <SchemaForm
              schema={classifySchema}
              columns={1}
              defaults={{ invoice_id: '', message: '' }}
              fields={[
                {
                  name: 'invoice_id',
                  label: 'About invoice',
                  type: 'select',
                  options: [
                    { value: '', label: 'Not specific' },
                    ...invoices.map((i) => ({ value: i.id, label: invoiceLabel(i) })),
                  ],
                },
                { name: 'message', label: "Customer's reply", type: 'textarea' },
              ]}
              submitLabel="Suggest a category"
              success="Suggestion ready below. Nothing is saved to your books until you confirm."
              onSubmit={(v) =>
                api('/ai/classify-reply', {
                  method: 'POST',
                  body: { customer_id: customerId, invoice_id: v.invoice_id || null, message: v.message },
                })
              }
            />
          ) : (
            <p role="status">
              AI classification is not configured on this server. Record disputes and promises from the invoice.
            </p>
          )
        }
      </Loaded>
      <div className="mt-4">
        <Loaded query={history} rows={2}>
          {(items) =>
            items.length === 0 ? (
              <p className="text-muted">No earlier suggestions for this customer.</p>
            ) : (
              <ul className="space-y-3">
                {items.map((item) => (
                  <Suggestion key={item.id} item={item} invoices={invoices} />
                ))}
              </ul>
            )
          }
        </Loaded>
      </div>
    </Panel>
  );
}

export function AssistantTab({ customerId }: { customerId: string }) {
  // All invoices, so that an older suggestion can still name its invoice.
  const invoices = useAll<Invoice>('/invoices', { customer_id: customerId, sort: 'due_date' });
  return (
    <div className="space-y-4">
      <Summary customerId={customerId} />
      <Loaded query={invoices}>
        {(rows) => (
          <>
            <Draft
              customerId={customerId}
              invoices={rows.filter((i) => i.lifecycle === 'issued' && i.status !== 'paid')}
            />
            <Classify customerId={customerId} invoices={rows} />
          </>
        )}
      </Loaded>
    </div>
  );
}
