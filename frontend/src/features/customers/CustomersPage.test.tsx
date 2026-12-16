import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { failure, mockFetch, page, renderApp } from '../../test/utils';
import CustomersPage from './CustomersPage';

describe('customers list', () => {
  it('shows a skeleton, then the empty state', async () => {
    mockFetch(() => page([]));
    renderApp(<CustomersPage />);

    expect(screen.getByRole('status', { name: 'Loading' })).toBeInTheDocument();
    expect(await screen.findByText('Nothing to show')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /new customer/i })).not.toBeInTheDocument();
  });

  it('shows the error with a retry that works', async () => {
    let fail = true;
    mockFetch(() => {
      if (fail) return failure(500, 'internal_error', 'Something went wrong.');
      return page([
        { id: 'c1', name: 'Sharma Traders', outstanding: '1234567.00', overdue: '0.00', disputed: '0.00' },
      ]);
    });
    renderApp(<CustomersPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Something went wrong.');

    fail = false;
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }));

    expect(await screen.findByRole('link', { name: 'Sharma Traders' })).toBeInTheDocument();
    expect(screen.getByText('₹12,34,567.00')).toBeInTheDocument();
  });

  it('sends URL filters to the server', async () => {
    const calls = mockFetch(() => page([]));
    renderApp(<CustomersPage />, { url: '/customers?search=sharma&sort=-overdue&page=2' });
    await screen.findByText('Nothing to show');

    const query = new URLSearchParams(calls[0]?.path.split('?')[1]);
    expect(Object.fromEntries(query)).toMatchObject({ search: 'sharma', sort: '-overdue', page: '2' });
  });
});
