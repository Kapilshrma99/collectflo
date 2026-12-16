import { z } from 'zod';
import { FormModal } from '../../components/SchemaForm';
import { api } from '../../lib/api';
import type { Customer } from '../../lib/types';
import { blanksToNull, gstin, optional, optionalEmail, optionalMoney, required, wireMoney } from '../../lib/validation';

const schema = z.object({
  name: required(200),
  contact_name: optional(120),
  gstin,
  phone: optional(32),
  email: optionalEmail,
  billing_address: optional(1000),
  payment_terms_days: z
    .string()
    .regex(/^\d{1,3}$/, 'Whole number of days')
    .refine((v) => Number(v) <= 365, 'At most 365 days'),
  credit_limit: optionalMoney,
  notes: optional(4000),
});

export function CustomerFormModal({
  customer,
  onClose,
  onSaved,
}: {
  customer?: Customer;
  onClose: () => void;
  onSaved?: (saved: Customer) => void;
}) {
  return (
    <FormModal
      title={customer ? `Edit ${customer.name}` : 'New customer'}
      onClose={onClose}
      schema={schema}
      defaults={{
        name: customer?.name ?? '',
        contact_name: customer?.contact_name ?? '',
        gstin: customer?.gstin ?? '',
        phone: customer?.phone ?? '',
        email: customer?.email ?? '',
        billing_address: customer?.billing_address ?? '',
        payment_terms_days: String(customer?.payment_terms_days ?? 30),
        credit_limit: customer?.credit_limit ?? '',
        notes: customer?.notes ?? '',
      }}
      fields={[
        { name: 'name', label: 'Customer name', required: true, wide: true },
        { name: 'contact_name', label: 'Contact person' },
        { name: 'phone', label: 'Phone' },
        { name: 'email', label: 'Email', type: 'email' },
        { name: 'gstin', label: 'GSTIN' },
        { name: 'payment_terms_days', label: 'Payment terms (days)', type: 'number', required: true },
        { name: 'credit_limit', label: 'Credit limit (₹)', type: 'money' },
        { name: 'billing_address', label: 'Billing address', type: 'textarea' },
        { name: 'notes', label: 'Notes', type: 'textarea' },
      ]}
      submitLabel={customer ? 'Save changes' : 'Add customer'}
      success={customer ? 'Customer saved' : 'Customer added'}
      onSubmit={async (values) => {
        const saved = await api<Customer>(customer ? `/customers/${customer.id}` : '/customers', {
          method: customer ? 'PATCH' : 'POST',
          body: blanksToNull({
            ...values,
            payment_terms_days: Number(values.payment_terms_days),
            credit_limit: wireMoney(values.credit_limit),
          }),
        });
        onSaved?.(saved);
      }}
    />
  );
}
