import { useNavigate } from 'react-router-dom';
import { z } from 'zod';
import { FormModal } from '../../components/SchemaForm';
import { api } from '../../lib/api';
import { DISPUTE_CATEGORIES, options } from '../../lib/labels';
import { formatMoney } from '../../lib/money';
import { useMemberOptions } from '../../lib/org';
import type { DisputeDetail, Invoice } from '../../lib/types';
import { money, required, wireMoney } from '../../lib/validation';

const schema = z.object({
  category: z.string(),
  disputed_amount: money,
  explanation: required(4000),
  assigned_to: z.string(),
});

export function DisputeFormModal({ invoice, onClose }: { invoice: Invoice; onClose: () => void }) {
  const navigate = useNavigate();
  const members = useMemberOptions();
  return (
    <FormModal
      title={`Raise a dispute on ${invoice.invoice_number}`}
      intro={`Balance ${formatMoney(invoice.balance)}. Only the disputed part is held back; the rest stays collectible.`}
      onClose={onClose}
      schema={schema}
      defaults={{ category: 'quantity_mismatch', disputed_amount: '', explanation: '', assigned_to: '' }}
      fields={[
        { name: 'category', label: 'Category', type: 'select', options: options(DISPUTE_CATEGORIES) },
        { name: 'disputed_amount', label: 'Disputed amount (₹)', type: 'money', required: true },
        {
          name: 'assigned_to',
          label: 'Assign to',
          type: 'select',
          wide: true,
          options: [{ value: '', label: 'Nobody yet' }, ...members],
        },
        { name: 'explanation', label: 'What does the customer say?', type: 'textarea', required: true },
      ]}
      submitLabel="Raise dispute"
      success="Dispute raised"
      onSubmit={async (values) => {
        const dispute = await api<DisputeDetail>('/disputes', {
          method: 'POST',
          body: {
            ...values,
            invoice_id: invoice.id,
            disputed_amount: wireMoney(values.disputed_amount),
            assigned_to: values.assigned_to || null,
          },
        });
        navigate(`/disputes/${dispute.id}`);
      }}
    />
  );
}
