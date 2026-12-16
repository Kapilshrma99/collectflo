import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { data, failure, mockFetch, page, renderApp, type Call } from '../../test/utils';
import RecordPaymentPage from './RecordPaymentPage';

const invoice = (id: string, balance: string) => ({
  id,
  invoice_number: id.toUpperCase(),
  due_date: '2026-11-01',
  status: 'overdue',
  balance,
});

function server(onPost: (call: Call, attempt: number) => Response) {
  let attempts = 0;
  const calls = mockFetch((call) => {
    if (call.method === 'POST') return onPost(call, ++attempts);
    if (call.path.startsWith('/invoices')) return page([invoice('a1', '0.10'), invoice('a2', '0.20')]);
    if (call.path.startsWith('/customers/c1')) return data({ id: 'c1', name: 'Sharma Traders' });
    return data({ timezone: 'Asia/Kolkata' });
  });
  return () => calls.filter((c) => c.method === 'POST');
}

async function openForm(amount: string) {
  renderApp(<RecordPaymentPage />, { url: '/payments/new?customer=c1' });
  await screen.findByLabelText('Amount for invoice A1');
  await userEvent.type(screen.getByLabelText(/amount received/i), amount);
}
const save = () => userEvent.click(screen.getByRole('button', { name: 'Record payment' }));

describe('record payment', () => {
  it('allocates in paise and sends an idempotency key', async () => {
    const posts = server(() => data({ id: 'p1', amount: '0.30' }, 201));
    await openForm('0.30');
    await userEvent.click(screen.getByRole('button', { name: 'Allocate oldest first' }));
    await save();

    await waitFor(() => expect(posts()).toHaveLength(1));
    expect(posts()[0]?.headers['Idempotency-Key']).toMatch(/^[0-9a-f]{32}$/);
    expect(posts()[0]?.body).toMatchObject({
      amount: '0.30',
      confirm_duplicate: false,
      allocations: [
        { invoice_id: 'a1', amount: '0.10' },
        { invoice_id: 'a2', amount: '0.20' },
      ],
    });
  });

  it('blocks allocations larger than the payment', async () => {
    const posts = server(() => data({}, 201));
    await openForm('0.25');
    await userEvent.type(screen.getByLabelText('Amount for invoice A1'), '0.10');
    await userEvent.type(screen.getByLabelText('Amount for invoice A2'), '0.20');
    await save();

    expect(await screen.findByText(/correct the allocation amounts/i)).toBeInTheDocument();
    expect(posts()).toHaveLength(0);
  });

  it('asks before recording a possible duplicate, then resends with the same key', async () => {
    const posts = server((_, attempt) =>
      attempt === 1
        ? failure(409, 'possible_duplicate', 'A payment of the same amount already exists.')
        : data({ id: 'p1', amount: '500.00' }, 201),
    );
    await openForm('500');
    await save();

    const dialog = await screen.findByRole('dialog', { name: 'Possible duplicate payment' });
    expect(dialog).toHaveTextContent('₹500.00');
    await userEvent.click(within(dialog).getByRole('button', { name: 'Record it anyway' }));

    await waitFor(() => expect(posts()).toHaveLength(2));
    const [first, second] = posts();
    expect(second?.body).toMatchObject({ confirm_duplicate: true, amount: '500' });
    expect(second?.headers['Idempotency-Key']).toBe(first?.headers['Idempotency-Key']);
  });

  it('keeps the key when the same payment is retried and changes it when the payment changes', async () => {
    const posts = server(() => failure(500, 'internal_error', 'Something went wrong.'));
    await openForm('10');
    await save();
    await waitFor(() => expect(posts()).toHaveLength(1));
    await save();
    await waitFor(() => expect(posts()).toHaveLength(2));
    await userEvent.type(screen.getByLabelText(/amount received/i), '0');
    await save();
    await waitFor(() => expect(posts()).toHaveLength(3));

    const keys = posts().map((c) => c.headers['Idempotency-Key']);
    expect(keys[1]).toBe(keys[0]);
    expect(keys[2]).not.toBe(keys[0]);
  });
});
