"""The single source of the role matrix. The initial data migration seeds it into the database."""

PERMISSIONS = [
    "org:write",
    "members:read", "members:write",
    "customers:read", "customers:write",
    "invoices:read", "invoices:write",
    "payments:read", "payments:write", "payments:reverse",
    "adjustments:write",
    "disputes:read", "disputes:write",
    "followups:read", "followups:write",
    "reports:read", "reports:export",
    "ai:use",
]

_READ = {p for p in PERMISSIONS if p.endswith(":read")}
_WORKFLOW = {"disputes:write", "followups:write", "ai:use"}

ROLES: dict[str, tuple[str, set[str]]] = {
    "owner": ("Owner", set(PERMISSIONS)),
    "admin": ("Admin", set(PERMISSIONS)),
    "finance_manager": ("Finance Manager", set(PERMISSIONS) - {"org:write", "members:write"}),
    "accountant": (
        "Accountant",
        _READ | _WORKFLOW | {
            "customers:write", "invoices:write", "payments:write", "payments:reverse",
            "adjustments:write", "reports:export",
        },
    ),
    "collection_executive": ("Collection Executive", _READ | _WORKFLOW | {"customers:write"}),
    "sales_executive": ("Sales Executive", _READ | _WORKFLOW),
    "read_only": ("Read Only", set(_READ)),
}
