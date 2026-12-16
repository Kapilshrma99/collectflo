# System design: domain rules

These rules are the specification for `backend/app/modules/ledger/`. Tests assert them.

## Invoice state
Stored: `lifecycle` = `draft | issued | cancelled`. Everything else is derived at read time,
so nothing goes stale overnight.

    balance       = total_amount - amount_paid - amount_adjusted
    disputed      = min(sum(disputed_amount of active disputes), balance)
    collectible   = balance - disputed
    is_overdue    = issued and balance > 0 and due_date < today
    days_overdue  = today - due_date when is_overdue else 0

Displayed `status`, first match wins:
`cancelled` → `draft` → `paid` (balance = 0) → `disputed` (disputed > 0) → `overdue` → `partially_paid` → `unpaid`.
The API also returns `is_overdue` and `has_open_dispute`, so a disputed invoice still shows as overdue.

An **active** dispute is `open`, `under_investigation`, `waiting_for_customer` or `waiting_for_internal`.

## What changes a balance
Only two things, both inside one transaction holding a row lock on the invoice:
1. A **payment allocation** (`amount_paid`).
2. An **adjustment**: `credit_note`, `tds` or `write_off` (`amount_adjusted`).

`amount_paid` and `amount_adjusted` are caches of those rows. A database CHECK keeps
`amount_paid + amount_adjusted <= total_amount`. There is no "mark as paid" endpoint.

## Payments
- One payment, many allocations. `sum(allocations) <= payment.amount`; the rest is unallocated (advance).
- All allocated invoices belong to the payment's customer and are `issued`.
- Never deleted. A payment is **reversed** with a reason (cheque bounce, entry error); its allocations stop counting.
- Duplicate guard: unique (organisation, method, reference) among non-reversed payments. Without a reference,
  a same customer + amount + date payment returns `409 possible_duplicate` until resent with `confirm_duplicate=true`.
- `Idempotency-Key` header: a retried request returns the original payment.

## Ageing
Buckets by days past due: `not_due`, `1_30`, `31_60`, `61_90`, `90_plus`. Ageing uses `balance`.

## Disputes
`disputed_amount > 0` and, with other active disputes on the invoice, `<= balance`.
Resolving may carry a credit-note adjustment (needs `adjustment:write`). Resolving or rejecting
needs resolution notes and releases the disputed amount. A closed dispute must be reopened before it can be
closed again, and only while its invoice is still issued. One live credit note per dispute, never above the
disputed amount.

## Payment promises
`pending → fulfilled | partially_fulfilled | missed | cancelled`.
- Fulfilled / partially fulfilled are set **only by a person**. The system reports
  `received_since_promise` (non-reversed allocations to that invoice dated on or after the promise was made).
- A daily job marks a pending promise `missed` when its date has passed **and** nothing was received.
  If money was received but nobody confirmed, it stays `pending` and is flagged `needs_review`.
- "Received since" also counts an earlier advance applied to the invoice after the promise was made.
- Cancelling an invoice, or settling it without money (TDS, credit note), withdraws its promises.
- "Promised" never exceeds what an invoice owes; "recovered" credits each rupee to one promise.

## Team membership
A membership grants nothing until the invitee accepts. The inviter is handed the link only for an account
that is new and belongs to their organisation alone; otherwise it goes by email, because whoever holds
the link sets the password.
Setting a password voids every outstanding reset and invitation link for that account, so someone
invited by two organisations at once must be re-invited by the second.

## Dates and money
Organisation timezone decides "today". INR, two decimals, `ROUND_HALF_UP`.
Invoice numbers are unique per organisation per Indian financial year (April–March),
because Tally series restart each year.

## Import
Two steps: upload → validated preview (nothing saved) → commit (all valid rows in one transaction).
A row may give `outstanding_amount` below `total_amount` (an invoice already part-paid in Tally).
The difference is recorded as a real payment with method `opening_balance`; it is excluded from
"collected this month".
