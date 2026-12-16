import os
from datetime import date, timedelta

os.environ["ENVIRONMENT"] = "test"

import pytest
from sqlalchemy import create_engine, text

from app.core.config import get_settings

_base = get_settings()
_admin_url = _base.database_url
_test_db = f"{_base.postgres_db}_test"
os.environ["DATABASE_URL"] = _admin_url.rsplit("/", 1)[0] + f"/{_test_db}"
os.environ["REDIS_URL"] = _base.redis_url.rsplit("/", 1)[0] + "/15"
os.environ["STORAGE_DIR"] = "storage/test"
os.environ["AI_PROVIDER"] = "disabled"
os.environ["EMAIL_BACKEND"] = "console"
get_settings.cache_clear()


def _create_database() -> None:
    admin = create_engine(_admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{_test_db}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{_test_db}"'))
    admin.dispose()


@pytest.fixture(scope="session")
def migrated():
    from alembic.config import Config

    from alembic import command

    _create_database()
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture(autouse=True)
def clean(migrated):
    import redis

    from app.core.db import engine
    from app.models import Base

    keep = {"roles", "permissions", "role_permissions"}
    names = ", ".join(t.name for t in Base.metadata.sorted_tables if t.name not in keep)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {names} CASCADE"))
    redis.from_url(os.environ["REDIS_URL"]).flushdb()


class Api:
    """A signed-in user, optionally bound to an organisation."""

    def __init__(self, client, token, org_id=None, email=None, user_id=None):
        self.client, self.token, self.org_id, self.email, self.user_id = client, token, org_id, email, user_id

    @property
    def headers(self):
        headers = {"Authorization": f"Bearer {self.token}"}
        if self.org_id:
            headers["X-Organization-Id"] = self.org_id
        return headers

    def request(self, method, path, **kwargs):
        headers = {**self.headers, **kwargs.pop("headers", {})}
        return self.client.request(method, f"/api/v1{path}", headers=headers, **kwargs)

    def get(self, path, **kw):
        return self.request("GET", path, **kw)

    def post(self, path, **kw):
        return self.request("POST", path, **kw)

    def patch(self, path, **kw):
        return self.request("PATCH", path, **kw)

    def delete(self, path, **kw):
        return self.request("DELETE", path, **kw)

    def ok(self, method, path, status=None, **kwargs):
        response = self.request(method, path, **kwargs)
        expected = (status,) if status else (200, 201)
        assert response.status_code in expected, f"{method} {path}: {response.status_code} {response.text}"
        return response.json()["data"]


PASSWORD = "correct-horse-battery-1"


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


def register(client, email, org_name=None) -> Api:
    client.cookies.clear()
    response = client.post(
        "/api/v1/auth/register", json={"email": email, "password": PASSWORD, "full_name": email.split("@")[0]}
    )
    assert response.status_code == 201, response.text
    data = response.json()["data"]
    api = Api(client, data["access_token"], email=email, user_id=data["user"]["id"])
    if org_name:
        api.org_id = api.ok("POST", "/organizations", json={"name": org_name})["id"]
    return api


@pytest.fixture
def owner(client) -> Api:
    return register(client, "owner@alpha.example.com", "Alpha Electricals")


@pytest.fixture
def outsider(client) -> Api:
    return register(client, "owner@beta.example.com", "Beta Hardware")


@pytest.fixture
def make_member(client, owner):
    """Invite a user with a role and accept the invitation."""

    def make(role: str, email: str | None = None) -> Api:
        email = email or f"{role}@alpha.example.com"
        invite = owner.ok("POST", "/users/invitations", json={"email": email, "full_name": role, "role": role})
        token = invite["invite_url"].split("token=")[1]
        response = client.post("/api/v1/auth/accept-invitation", json={"token": token, "password": PASSWORD})
        assert response.status_code == 200, response.text
        data = response.json()["data"]
        client.cookies.clear()
        return Api(client, data["access_token"], owner.org_id, email, data["user"]["id"])

    return make


def day(offset: int = 0) -> str:
    return (date.today() + timedelta(days=offset)).isoformat()


@pytest.fixture
def customer(owner):
    return owner.ok("POST", "/customers", json={"name": "Sharma Traders", "payment_terms_days": 30})


@pytest.fixture
def make_invoice(owner, customer):
    counter = {"n": 0}

    def make(total="1000.00", due=-10, issued=None, customer_id=None, **extra):
        counter["n"] += 1
        body = {
            "customer_id": customer_id or customer["id"],
            "invoice_number": f"INV-{counter['n']:04d}",
            "invoice_date": day(issued if issued is not None else min(due, 0) - 30),
            "due_date": day(due),
            "total_amount": total,
            **extra,
        }
        return owner.ok("POST", "/invoices", json=body)

    return make
