# Database

All ids are UUID. All tables have `created_at`; mutable ones have `updated_at`.
Tenant tables have `organization_id` and `UNIQUE (organization_id, id)`.

```mermaid
erDiagram
  organizations ||--o{ organization_members : has
  users ||--o{ organization_members : joins
  roles ||--o{ organization_members : grants
  roles ||--o{ role_permissions : has
  permissions ||--o{ role_permissions : in
  organizations ||--o{ customers : owns
  customers ||--o{ invoices : billed
  invoices ||--o{ invoice_items : lines
  customers ||--o{ payments : pays
  payments ||--o{ payment_allocations : splits
  invoices ||--o{ payment_allocations : receives
  invoices ||--o{ invoice_adjustments : reduced_by
  invoices ||--o{ disputes : contested_by
  disputes ||--o{ dispute_attachments : evidence
  disputes ||--o{ dispute_comments : discussion
  customers ||--o{ followups : contacted
  invoices ||--o{ payment_promises : promised
  organizations ||--o{ activity_logs : audits
  organizations ||--o{ notifications : sends
  organizations ||--o{ import_jobs : runs
  organizations ||--o{ ai_classifications : records
```

## Additions beyond the brief
- `invoice_adjustments`: credit notes, TDS, write-offs.
- `dispute_comments`: internal comments.
- `refresh_tokens`, `user_tokens` (password reset, invitations): authentication.

## Key constraints
| Table | Constraint |
|---|---|
| users | unique lower(email) |
| organization_members | `accepted_at` null until the invitation is accepted |
| user_tokens | invitation tokens reference one membership |
| organization_members | unique (organization_id, user_id) |
| customers | unique (organization_id, lower(name)) among non-archived |
| invoices | unique (organization_id, financial_year, lower(invoice_number)); total > 0; paid, adjusted >= 0; paid + adjusted <= total; due_date >= invoice_date |
| payments | amount > 0; partial unique (organization_id, method, lower(reference)) where not reversed; unique (organization_id, idempotency_key) |
| payment_allocations | amount > 0; unique (payment_id, invoice_id) |
| notifications | unique (organization_id, user_id, dedupe_key) |

## Indexes
`organization_id` leads every tenant index: invoices (customer_id), (due_date), (lifecycle);
payments (received_on); disputes (status), (assigned_to); followups (assigned_to, due_on);
promises (status, promised_date); activity_logs (entity_type, entity_id).

Customers are archived, not deleted, once they have invoices. Invoices are cancelled, not deleted,
once issued. Financial rows are never hard-deleted.
