import { zodResolver } from '@hookform/resolvers/zod';
import { useQueryClient } from '@tanstack/react-query';
import { Plus, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { useFieldArray, useForm, useWatch } from 'react-hook-form';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { z } from 'zod';
import { CustomerPicker } from '../../components/CustomerPicker';
import { Field, FormError } from '../../components/Field';
import { applyServerErrors } from '../../components/form';
import { Loaded } from '../../components/states';
import { inputClass } from '../../components/styles';
import { useToast } from '../../components/toastContext';
import { Button, ButtonLink, PageHeader, Panel } from '../../components/ui';
import { api } from '../../lib/api';
import { formatPaise, lineTotalPaise } from '../../lib/money';
import { useToday } from '../../lib/org';
import { useItem } from '../../lib/query';
import type { InvoiceDetail } from '../../lib/types';
import { date, money, optional, optionalDate, required, wireMoney } from '../../lib/validation';

const itemSchema = z.object({
  description: required(300),
  quantity: z
    .string()
    .regex(/^\d{1,9}(\.\d{1,3})?$/, 'Up to 3 decimals')
    .refine((v) => Number(v) > 0, 'Above zero'),
  unit_price: money,
});

const schema = z
  .object({
    customer_id: z.string().min(1, 'Choose a customer'),
    invoice_number: required(64),
    invoice_date: date,
    due_date: optionalDate,
    total_amount: z.string(),
    notes: optional(4000),
    items: z.array(itemSchema).max(200),
  })
  .superRefine((v, ctx) => {
    if (v.items.length === 0 && !money.safeParse(v.total_amount).success)
      ctx.addIssue({ code: 'custom', path: ['total_amount'], message: 'Enter a total or add line items' });
    if (v.due_date && v.due_date < v.invoice_date)
      ctx.addIssue({ code: 'custom', path: ['due_date'], message: 'Cannot be before the invoice date' });
  });

type Values = z.infer<typeof schema>;

const HEADER_FIELDS = ['invoice_number', 'invoice_date', 'due_date', 'total_amount', 'notes', 'customer_id'];

function InvoiceForm({ invoice }: { invoice?: InvoiceDetail }) {
  const navigate = useNavigate();
  const toast = useToast();
  const client = useQueryClient();
  const today = useToday();
  const [params] = useSearchParams();
  const [formError, setFormError] = useState('');
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      customer_id: invoice?.customer_id ?? params.get('customer') ?? '',
      invoice_number: invoice?.invoice_number ?? '',
      invoice_date: invoice?.invoice_date ?? today,
      due_date: invoice?.due_date ?? '',
      total_amount: invoice?.total_amount ?? '',
      notes: invoice?.notes ?? '',
      items: [],
    },
  });
  const lines = useFieldArray({ control: form.control, name: 'items' });
  const items = useWatch({ control: form.control, name: 'items' });
  const customerId = useWatch({ control: form.control, name: 'customer_id' });
  const { errors, isSubmitting, dirtyFields } = form.formState;
  const hasItems = invoice ? invoice.items.length > 0 : lines.fields.length > 0;
  const itemsTotal = items.reduce((sum, i) => sum + (lineTotalPaise(i.quantity, i.unit_price) ?? 0), 0);

  const save = (draft: boolean) =>
    form.handleSubmit(async () => {
      setFormError('');
      const values = form.getValues();
      try {
        let saved: InvoiceDetail;
        if (invoice) {
          // Only what changed: the server refuses to rewrite invoices that have money against them.
          const body: Record<string, string | null> = {};
          if (dirtyFields.invoice_number) body.invoice_number = values.invoice_number;
          if (dirtyFields.invoice_date) body.invoice_date = values.invoice_date;
          if (dirtyFields.due_date && values.due_date) body.due_date = values.due_date;
          if (dirtyFields.total_amount && !hasItems) body.total_amount = wireMoney(values.total_amount);
          if (dirtyFields.notes) body.notes = values.notes || null;
          saved = await api<InvoiceDetail>(`/invoices/${invoice.id}`, { method: 'PATCH', body });
        } else {
          saved = await api<InvoiceDetail>('/invoices', {
            method: 'POST',
            body: {
              customer_id: values.customer_id,
              invoice_number: values.invoice_number,
              invoice_date: values.invoice_date,
              due_date: values.due_date || null,
              total_amount: values.items.length ? null : wireMoney(values.total_amount),
              items: values.items.map((i) => ({ ...i, unit_price: wireMoney(i.unit_price) })),
              notes: values.notes || null,
              draft,
            },
          });
        }
        void client.invalidateQueries();
        toast.success(invoice ? 'Invoice saved' : draft ? 'Draft saved' : 'Invoice created');
        navigate(`/invoices/${saved.id}`);
      } catch (error) {
        const names = [
          ...HEADER_FIELDS,
          ...values.items.flatMap((_, i) => [
            `items.${i}.description`,
            `items.${i}.quantity`,
            `items.${i}.unit_price`,
          ]),
        ];
        setFormError(applyServerErrors(error, form.setError, names));
      }
    });

  const text = (name: 'invoice_number' | 'invoice_date' | 'due_date', title: string, type = 'text', hint?: string) => (
    <Field label={title} error={errors[name]?.message} hint={hint}>
      {(control) => <input {...control} {...form.register(name)} type={type} className={inputClass} />}
    </Field>
  );

  return (
    <form
      noValidate
      onSubmit={(e) => {
        e.preventDefault();
        void save(false)();
      }}
      className="max-w-4xl space-y-4"
    >
      <FormError message={formError} />
      <Panel title="Invoice">
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="sm:col-span-2">
            {invoice ? (
              <p>
                Customer: <strong>{invoice.customer_name}</strong>
              </p>
            ) : (
              <CustomerPicker
                value={customerId}
                error={errors.customer_id?.message}
                onChange={(id) => form.setValue('customer_id', id, { shouldValidate: Boolean(id) })}
              />
            )}
          </div>
          {text('invoice_number', 'Invoice number')}
          {text('invoice_date', 'Invoice date', 'date')}
          {text('due_date', 'Due date', 'date', invoice ? undefined : "Blank uses the customer's payment terms")}
          {!hasItems && (
            <Field label="Total amount (₹)" error={errors.total_amount?.message}>
              {(control) => (
                <input
                  {...control}
                  {...form.register('total_amount')}
                  inputMode="decimal"
                  className={`${inputClass} text-right tabular-nums`}
                />
              )}
            </Field>
          )}
          <Field label="Notes" error={errors.notes?.message} className="sm:col-span-2">
            {(control) => (
              <textarea {...control} {...form.register('notes')} rows={2} className={`${inputClass} h-auto py-1`} />
            )}
          </Field>
        </div>
      </Panel>
      {invoice ? (
        hasItems && <p className="text-muted">Line items and the total they add up to cannot be changed.</p>
      ) : (
        <Panel
          title="Line items (optional)"
          actions={
            <Button small onClick={() => lines.append({ description: '', quantity: '1', unit_price: '' })}>
              <Plus className="size-3" aria-hidden /> Add line
            </Button>
          }
        >
          {lines.fields.length === 0 && <p className="text-muted">No lines. The total above is used.</p>}
          <div className="space-y-3">
            {lines.fields.map((line, index) => {
              const error = errors.items?.[index];
              const total = lineTotalPaise(items[index]?.quantity ?? '', items[index]?.unit_price ?? '');
              return (
                <div key={line.id} className="grid gap-2 sm:grid-cols-[1fr_6rem_8rem_8rem_auto]">
                  <Field label={`Description, line ${index + 1}`} error={error?.description?.message}>
                    {(c) => <input {...c} {...form.register(`items.${index}.description`)} className={inputClass} />}
                  </Field>
                  <Field label="Quantity" error={error?.quantity?.message}>
                    {(c) => (
                      <input
                        {...c}
                        {...form.register(`items.${index}.quantity`)}
                        inputMode="decimal"
                        className={`${inputClass} text-right`}
                      />
                    )}
                  </Field>
                  <Field label="Unit price (₹)" error={error?.unit_price?.message}>
                    {(c) => (
                      <input
                        {...c}
                        {...form.register(`items.${index}.unit_price`)}
                        inputMode="decimal"
                        className={`${inputClass} text-right`}
                      />
                    )}
                  </Field>
                  <div className="text-right">
                    <span className="mb-1 block text-xs text-muted">Amount</span>
                    <span className="tabular-nums">{total === null ? '—' : formatPaise(total)}</span>
                  </div>
                  <div className="self-end">
                    <Button small aria-label={`Remove line ${index + 1}`} onClick={() => lines.remove(index)}>
                      <Trash2 className="size-3" aria-hidden />
                    </Button>
                  </div>
                </div>
              );
            })}
          </div>
          {hasItems && (
            <p className="mt-3 text-right font-semibold tabular-nums">Total {formatPaise(itemsTotal)}</p>
          )}
        </Panel>
      )}
      <div className="flex flex-wrap justify-end gap-2">
        <ButtonLink to={invoice ? `/invoices/${invoice.id}` : '/invoices'}>Cancel</ButtonLink>
        {!invoice && (
          <Button busy={isSubmitting} onClick={() => void save(true)()}>
            Save as draft
          </Button>
        )}
        <Button type="submit" variant="primary" busy={isSubmitting}>
          {invoice ? 'Save changes' : 'Create and issue'}
        </Button>
      </div>
    </form>
  );
}

export default function InvoiceFormPage() {
  const { id } = useParams();
  const query = useItem<InvoiceDetail>(`/invoices/${id}`, undefined, Boolean(id));
  return (
    <>
      <PageHeader title={id ? 'Edit invoice' : 'New invoice'} />
      {id ? <Loaded query={query}>{(invoice) => <InvoiceForm invoice={invoice} />}</Loaded> : <InvoiceForm />}
    </>
  );
}
