import { screen } from '@testing-library/react';
import { renderApp } from '../test/utils';
import { RequirePermission } from './guards';

const guarded = (
  <RequirePermission permission="payments:write">
    <p>Record a payment</p>
  </RequirePermission>
);

describe('RequirePermission', () => {
  it('shows the page to a role that holds the permission', () => {
    renderApp(guarded, { permissions: ['payments:write'] });
    expect(screen.getByText('Record a payment')).toBeInTheDocument();
  });

  it('explains the refusal to a role that does not', () => {
    renderApp(guarded, { permissions: ['payments:read'] });
    expect(screen.queryByText('Record a payment')).not.toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent('You do not have access to this');
  });
});
