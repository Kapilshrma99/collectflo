# API contracts (v1)

Base `/api/v1`. Live schema: `/api/docs`.

- Success: `{"data": ..., "meta": {"page","page_size","total"}}` (`meta` only on lists).
- Error: `{"error": {"code","message","details"}}`.
- Lists accept `page`, `page_size` (max 100), `sort` (`field` or `-field`), `search`.
- Money is a string (`"1250.00"`), dates `YYYY-MM-DD`, timestamps ISO-8601 UTC.
- Auth: `Authorization: Bearer <access>`; tenant routes also need `X-Organization-Id`.
- Machine-readable copy: [openapi.json](openapi.json).

| Area | Endpoints |
|---|---|
| auth | POST register, login, refresh, logout, forgot-password, reset-password, accept-invitation, change-password; GET me; PATCH me |
| organizations | POST /; GET, PATCH /current |
| users | GET /; POST /invitations; PATCH /{member_id}; GET /roles |
| customers | GET, POST /; GET, PATCH, DELETE /{id}; POST /{id}/restore. History comes from the list endpoints filtered by `customer_id` |
| invoices | GET, POST /; GET, PATCH /{id}; POST /{id}/issue, /{id}/cancel, /{id}/adjustments, /{id}/adjustments/{adj_id}/reverse |
| imports | GET /invoices/import/template; POST /invoices/import/preview; POST /invoices/import/{job_id}/commit |
| payments | GET, POST /; GET /{id}; POST /{id}/allocations; POST /{id}/reverse |
| disputes | GET, POST /; GET, PATCH /{id}; POST /{id}/status, /{id}/comments, /{id}/attachments; GET /{id}/attachments/{att_id} |
| followups | GET, POST /; GET, PATCH /{id}; POST /{id}/complete, /{id}/cancel |
| promises | GET, POST /; POST /{id}/status |
| dashboard | GET /summary, /ageing, /collections, /disputes, /performance |
| reports | GET /{name}, /{name}.csv for outstanding, ageing, overdue, disputed, missed-promises, performance, collections |
| notifications | GET /, /unread-count; POST /{id}/read, /read-all |
| activity | GET /?entity_type&entity_id |
| ai | GET /status, /classifications; POST /classify-reply, /draft-message, /customers/{id}/summary, /classifications/{id}/confirm, /reject |
