# ADR-0001: core decisions (2026-12-14)

| Decision | Why | Trade-off |
|---|---|---|
| Modular monolith | one team, one database, financial transactions | split later if needed |
| Sync SQLAlchemy | simpler, predictable transactions | threadpool concurrency |
| Derived invoice status | never stale | list filters use SQL expressions |
| Cached paid/adjusted on invoice | fast lists, DB-enforced ceiling | must be written only by ledger |
| Composite tenant foreign keys, no RLS yet | strong guarantee, little machinery | RLS is a later hardening step |
| Roles and permissions seeded from one code matrix | auditable, no role editor in MVP | custom roles need work |
| Invoice adjustments (credit note, TDS, write-off) | real Indian receivables never close otherwise | one more concept |
| Reverse, never delete, payments | audit trail, cheque bounces | — |
| CSV import runs in the request (5,000 row cap) | preview needs an immediate answer | move to Celery for bigger files |
| Local volume for attachments | no cloud account needed | swap storage adapter for S3 later |
