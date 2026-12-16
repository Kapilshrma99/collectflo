# UI design

Desktop first: fixed navy sidebar (drawer under 1024px), top bar with organisation, notifications, user.

## Navigation
Dashboard · Customers · Invoices · Payments · Disputes · Follow-ups · Promises · Reports · Team · Settings

## Patterns
- **List:** title and primary action, filter bar (kept in the URL), table, pagination.
  Tables scroll horizontally on small screens.
- **Detail:** summary strip of money figures, then tabs for history.
- **Forms:** modal for short forms, inline errors under fields, submit disabled while saving.
- **States:** skeleton while loading; empty state says what to do next; errors offer Retry.
- **Destructive or financial reversals:** confirmation dialog naming the record and amount.
- **Permissions:** actions the role cannot perform are not shown (the server still enforces).
- **Accessibility:** labelled controls, visible focus, focus trapped in modals, AA contrast.

## Dashboard order
Money figures first, then "needs attention" (missed promises, overdue follow-ups), then charts.
