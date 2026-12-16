import { zodResolver } from '@hookform/resolvers/zod';
import { useQueryClient } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { useForm, useWatch } from 'react-hook-form';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { z } from 'zod';
import { ConfirmDialog } from '../../components/ConfirmDialog';
import { CustomerPicker } from '../../components/CustomerPicker';
import { Field, FormError } from '../../components/Field';
import { applyServerErrors } from '../../components/form';
import { EmptyState, Loaded } from '../../components/states';
import { inputClass } from '../../components/styles';
import { useToast } from '../../components/toastContext';
import { Button, ButtonLink, PageHeader, Panel } from '../../components/ui';
import { api, ApiError } from '../../lib/api';
import { newKey } from '../../lib/idempotency';
import { label, METHODS } from '../../lib/labels';
import { formatMoney, toPaise } from '../../lib/money';
import { useToday } from '../../lib/org';
import { useAll } from '../../lib/query';
import type { Invoice, Payment } from '../../lib/types';
import { date, money, optional, wireMoney } from '../../lib/validation';
import { checkAllocations, type Allocations } from './allocation';
import { AllocationEditor } from './AllocationEditor';

const schema = z.object({
  customer_id: z.string().min(1, 'Choose a customer'),
  amount: money,
  received_on: date,
  method: z.string(),
  reference: optional(64),
  notes: optional(2000),
});
type Values = z.infer<typeof schema>;
const FIELDS = ['customer_id', 'amount', 'received_on', 'method', 'reference', 'notes'];

interface Attempt {
  key: string;
  body: Record<string, unknown> & { amount: string };
}

export default function RecordPaymentPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const toast = useToast();
  const client = useQueryClient();
  const today = useToday();
  const [allocations, setAllocations] = useState<Allocations>({});
  const [formError, setFormError] = useState('');
  const [duplicate, setDuplicate] = useState<Attempt | null>(null);
  const [resending, setResending] = useState(false);
  // One key per submission; retrying the same payment reuses it, so it cannot be recorded twice.
  const attemptKey = useRef<{ fingerprint: string; key: string } | null>(null);

  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      customer_id: params.get('customer') ?? '',
      amount: '',
      received_on: today,
      method: 'bank_transfer',
      reference: '',
      notes: '',
    },
  });
  const customerId = useWatch({ control: form.control, name: 'customer_id' });
  const amount = useWatch({ control: form.control, name: 'amount' });
  const { errors, isSubmitting } = form.formState;

  const open = useAll<Invoice>(
    '/invoices',
    { customer_id: customerId, open_only: true, sort: 'due_date' },
    Boolean(customerId),
  );
  const invoices = open.data ?? [];
  const requested = params.get('invoice');
  const suggested = invoices.find((i) => i.id === requested);

  const send = async (attempt: Attempt, confirmed: boolean) => {
    try {
      const payment = await api<Payment>('/payments', {
        method: 'POST',
        body: { ...attempt.body, confirm_duplicate: confirmed },
        headers: { 'Idempotency-Key': attempt.key },
      });
      attemptKey.current = null;
      setDuplicate(null);
      void client.invalidateQueries();
      toast.success(`Payment of ${formatMoney(payment.amount)} recorded`);
      navigate(`/payments?payment=${payment.id}`);
    } catch (error) {
      if (error instanceof ApiError && error.code === 'possible_duplicate' && !confirmed) {
        setDuplicate(attempt);
        return;
      }
      setDuplicate(null);
      setFormError(applyServerErrors(error, form.setError, FIELDS));
    }
  };

  const submit = form.handleSubmit(async (values) => {
    setFormError('');
    const check = checkAllocations(invoices, allocations, toPaise(values.amount));
    if (!check.valid) {
      setFormError('Correct the allocation amounts before saving.');
      return;
    }
    const body = {
      customer_id: values.customer_id,
      amount: wireMoney(values.amount),
      received_on: values.received_on,
      method: values.method,
      reference: values.reference.trim() || null,
      notes: values.notes || null,
      allocations: check.rows,
    };
    const fingerprint = JSON.stringify(body);
    if (attemptKey.current?.fingerprint !== fingerprint) attemptKey.current = { fingerprint, key: newKey() };
    await send({ key: attemptKey.current.key, body }, false);
  });

  return (
    <>
      <PageHeader title="Record a payment" actions={<ButtonLink to="/payments">Back to payments</ButtonLink>} />
      <form noValidate onSubmit={(e) => void submit(e)} className="max-w-4xl space-y-4">
        <FormError message={formError} />
        <Panel title="Receipt">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <CustomerPicker
                value={customerId}
                error={errors.customer_id?.message}
                onChange={(id) => {
                  form.setValue('customer_id', id, { shouldValidate: Boolean(id) });
                  setAllocations({});
                }}
              />
            </div>
            <Field label="Amount received (₹)" error={errors.amount?.message} required>
              {(c) => (
                <input
                  {...c}
                  {...form.register('amount')}
                  inputMode="decimal"
                  autoComplete="off"
                  className={`${inputClass} text-right tabular-nums`}
                />
              )}
            </Field>
            <Field label="Received on" error={errors.received_on?.message} required>
              {(c) => (
                <input {...c} {...form.register('received_on')} type="date" max={today} className={inputClass} />
              )}
            </Field>
            <Field label="Method" error={errors.method?.message}>
              {(c) => (
                <select {...c} {...form.register('method')} className={inputClass}>
                  {METHODS.map((m) => (
                    <option key={m} value={m}>
                      {label(m)}
                    </option>
                  ))}
                </select>
              )}
            </Field>
            <Field label="Reference (UTR, cheque number)" error={errors.reference?.message}>
              {(c) => <input {...c} {...form.register('reference')} autoComplete="off" className={inputClass} />}
            </Field>
            <Field label="Notes" error={errors.notes?.message} className="sm:col-span-2">
              {(c) => (
                <textarea {...c} {...form.register('notes')} rows={2} className={`${inputClass} h-auto py-1`} />
              )}
            </Field>
          </div>
        </Panel>
        <Panel title="Apply to invoices" flush>
          {!customerId ? (
            <EmptyState title="Choose a customer to see open invoices" />
          ) : (
            <Loaded query={open}>
              {(rows) =>
                rows.length === 0 ? (
                  <EmptyState title="No open invoices">The whole amount is held as an advance.</EmptyState>
                ) : (
                  <>
                    {suggested && !allocations[suggested.id] && (
                      <p className="px-3 pt-2">
                        <Button
                          small
                          onClick={() => {
                            setAllocations({ ...allocations, [suggested.id]: suggested.balance });
                            if (!amount) form.setValue('amount', suggested.balance);
                          }}
                        >
                          Pay invoice {suggested.invoice_number} in full ({formatMoney(suggested.balance)})
                        </Button>
                      </p>
                    )}
                    <AllocationEditor
                      invoices={rows}
                      values={allocations}
                      onChange={setAllocations}
                      available={toPaise(amount)}
                    />
                  </>
                )
              }
            </Loaded>
          )}
        </Panel>
        <div className="flex justify-end gap-2">
          <ButtonLink to="/payments">Cancel</ButtonLink>
          <Button
            type="submit"
            variant="primary"
            busy={isSubmitting}
            disabled={Boolean(customerId) && !open.data}
          >
            Record payment
          </Button>
        </div>
      </form>
      {duplicate && (
        <ConfirmDialog
          title="Possible duplicate payment"
          confirmLabel="Record it anyway"
          busy={resending}
          onClose={() => setDuplicate(null)}
          onConfirm={() => {
            setResending(true);
            void send(duplicate, true).finally(() => setResending(false));
          }}
        >
          <p>
            A payment of {formatMoney(duplicate.body.amount)} from this customer on this date is already
            recorded. Continue only if this is a second, separate receipt.
          </p>
        </ConfirmDialog>
      )}
    </>
  );
}
