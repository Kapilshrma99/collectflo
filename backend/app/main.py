import logging

import redis
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import engine
from app.core.errors import install_error_handlers
from app.modules.activity.router import router as activity
from app.modules.ai.router import router as ai
from app.modules.auth.router import router as auth
from app.modules.customers.router import router as customers
from app.modules.disputes.router import router as disputes
from app.modules.followups.router import router as followups
from app.modules.imports.router import router as imports
from app.modules.invoices.router import router as invoices
from app.modules.notifications.router import router as notifications
from app.modules.organizations.router import router as organizations
from app.modules.payments.router import router as payments
from app.modules.promises.router import router as promises
from app.modules.reports.router import dashboard, reports
from app.modules.users.router import router as users

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

# imports precede invoices so /invoices/import/* is not read as an invoice id.
ROUTERS = [auth, organizations, users, activity, customers, imports, invoices, payments,
           disputes, followups, promises, notifications, dashboard, reports, ai]


def create_app() -> FastAPI:
    app = FastAPI(
        title="CollectFlow API", version="0.1.0",
        docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None,
    )
    install_error_handlers(app)
    for router in ROUTERS:
        app.include_router(router, prefix="/api/v1")

    @app.get("/health/live", include_in_schema=False)
    def live():
        return {"status": "ok"}

    @app.get("/health/ready", include_in_schema=False)
    def ready():
        checks = {}
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            checks["database"] = "ok"
        except Exception:
            checks["database"] = "failed"
        try:
            redis.from_url(get_settings().redis_url, socket_timeout=1).ping()
            checks["redis"] = "ok"
        except redis.RedisError:
            checks["redis"] = "failed"
        healthy = all(v == "ok" for v in checks.values())
        return JSONResponse({"status": "ok" if healthy else "degraded", **checks}, 200 if healthy else 503)

    return app


app = create_app()
