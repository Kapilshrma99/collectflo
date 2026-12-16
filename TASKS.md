# Tasks

Status: todo · doing · review · done

| ID | Description | Owner | Pri | Depends | Status | Acceptance |
|---|---|---|---|---|---|---|
| T-01 | Product and architecture docs | PM, Architect | P0 | — | done | Phase 1 docs exist |
| T-02 | Backend, database, compose foundation | DevOps, DB | P0 | T-01 | done | health checks green, migrations apply |
| T-03 | Auth, organisations, RBAC | Backend | P0 | T-02 | done | tenant isolation tests pass |
| T-04 | Customers, invoices, ledger | Backend | P0 | T-03 | done | ledger rules tested |
| T-05 | Payments, adjustments, reversals | Backend | P0 | T-04 | done | no overpayment, no duplicates |
| T-06 | CSV import | Backend | P0 | T-05 | done | preview, errors, opening balance |
| T-07 | Disputes, follow-ups, promises, activity | Backend | P0 | T-05 | done | partial dispute stays collectible |
| T-08 | Dashboard, reports, exports, notifications, jobs | Backend | P1 | T-07 | done | figures reconcile with records |
| T-09 | AI assistant adapter | AI | P1 | T-07 | done | validated JSON, confirm before save |
| T-10 | Frontend, all 20 pages | Frontend | P0 | T-03..T-09 | review | every button works; build and tests pass |
| T-11 | End-to-end tests, security review, fixes | QA, Security | P0 | T-10 | done | no open critical or high findings |
| T-12 | Production preparation | DevOps, Docs | P1 | T-11 | done | deploy and backup docs, readiness report |
| T-13 | Independent frontend review | Code Reviewer | P1 | T-10 | todo | findings fixed or accepted |
