import re

from tests.conftest import PASSWORD, Api, register

CSRF = {"X-CollectFlow-Client": "web"}


def login(client, email, password=PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_register_then_me_lists_organisation(owner):
    me = owner.ok("GET", "/auth/me")
    assert me["email"] == owner.email
    assert [(m["organization_name"], m["role"]) for m in me["memberships"]] == [("Alpha Electricals", "owner")]
    assert "payments:write" in me["memberships"][0]["permissions"]


def test_password_is_not_returned_or_stored_plain(client, owner):
    from sqlalchemy import select

    from app.core.db import SessionLocal
    from app.models import User

    with SessionLocal() as db:
        stored = db.scalars(select(User.password_hash)).one()
    assert stored.startswith("$argon2id$")


def test_duplicate_email_is_rejected_case_insensitively(client, owner):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": owner.email.upper(), "password": PASSWORD, "full_name": "x"},
    )
    assert response.status_code == 409


def test_validation_error_does_not_echo_the_password(client):
    response = client.post(
        "/api/v1/auth/register", json={"email": "a@example.com", "password": "short", "full_name": "x"}
    )
    assert response.status_code == 422
    assert "short" not in response.text


def test_wrong_password_and_unknown_email_look_the_same(client, owner):
    wrong = login(client, owner.email, "wrong-password-123")
    unknown = login(client, "nobody@example.com", "wrong-password-123")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_login_is_rate_limited(client, owner):
    statuses = [login(client, owner.email, "wrong-password-123").status_code for _ in range(11)]
    assert statuses[-1] == 429


def test_refresh_rotates_and_reuse_revokes_the_session(client, owner):
    client.cookies.clear()
    assert login(client, owner.email).status_code == 200
    first = client.cookies.get("cf_refresh")
    rotated = client.post("/api/v1/auth/refresh", headers=CSRF)
    assert rotated.status_code == 200
    second = client.cookies.get("cf_refresh")
    assert second != first

    client.cookies.clear()
    client.cookies.set("cf_refresh", first)
    assert client.post("/api/v1/auth/refresh", headers=CSRF).status_code == 401
    client.cookies.clear()
    client.cookies.set("cf_refresh", second)
    assert client.post("/api/v1/auth/refresh", headers=CSRF).status_code == 401


def test_refresh_requires_the_client_header(client, owner):
    login(client, owner.email)
    assert client.post("/api/v1/auth/refresh").status_code == 403


def test_refresh_cookie_is_http_only(client, owner):
    header = login(client, owner.email).headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=strict" in header and "path=/api/v1/auth" in header


def test_logout_ends_the_refresh_session(client, owner):
    client.cookies.clear()
    login(client, owner.email)
    token = client.cookies.get("cf_refresh")
    assert client.post("/api/v1/auth/logout", headers=CSRF).status_code == 200
    client.cookies.set("cf_refresh", token)
    assert client.post("/api/v1/auth/refresh", headers=CSRF).status_code == 401


def test_password_reset_works_once_and_ends_existing_sessions(client, owner, monkeypatch):
    sent = []
    monkeypatch.setattr("app.core.email.send_email", lambda to, subject, body: sent.append((to, body)))
    assert client.post("/api/v1/auth/forgot-password", json={"email": owner.email}).status_code == 200
    token = re.search(r"token=([\w-]+)", sent[0][1]).group(1)
    body = {"token": token, "password": "a-brand-new-password-9"}
    assert client.post("/api/v1/auth/reset-password", json=body).status_code == 200
    assert client.post("/api/v1/auth/reset-password", json=body).status_code == 400
    assert login(client, owner.email).status_code == 401
    assert login(client, owner.email, "a-brand-new-password-9").status_code == 200
    assert owner.get("/auth/me").status_code == 401


def test_forgot_password_does_not_reveal_unknown_emails(client, owner, monkeypatch):
    sent = []
    monkeypatch.setattr("app.core.email.send_email", lambda *a: sent.append(a))
    known = client.post("/api/v1/auth/forgot-password", json={"email": owner.email})
    unknown = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})
    assert known.json() == unknown.json() and len(sent) == 1


def test_protected_endpoint_needs_a_token(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert Api(client, "garbage").get("/auth/me").status_code == 401


# --- organisations, members and roles ---------------------------------------------------


def test_cannot_use_another_organisations_id(owner, outsider):
    intruder = Api(owner.client, outsider.token, owner.org_id)
    assert intruder.get("/organizations/current").status_code == 403


def test_only_owner_or_admin_updates_the_organisation(owner, make_member):
    accountant = make_member("accountant")
    assert accountant.patch("/organizations/current", json={"name": "Hacked"}).status_code == 403
    assert owner.ok("PATCH", "/organizations/current", json={"name": "Alpha Pvt Ltd"})["name"] == "Alpha Pvt Ltd"


def test_read_only_cannot_invite(make_member):
    reader = make_member("read_only")
    response = reader.post(
        "/users/invitations", json={"email": "x@example.com", "full_name": "x", "role": "admin"}
    )
    assert response.status_code == 403


def test_admin_cannot_grant_or_change_owner(owner, make_member):
    admin = make_member("admin")
    grant = admin.post("/users/invitations", json={"email": "x@example.com", "full_name": "x", "role": "owner"})
    assert grant.status_code == 403
    owner_row = next(m for m in admin.ok("GET", "/users") if m["role"] == "owner")
    assert admin.patch(f"/users/{owner_row['id']}", json={"is_active": False}).status_code == 403


def test_last_owner_cannot_be_removed(owner):
    me = owner.ok("GET", "/users")[0]
    assert owner.patch(f"/users/{me['id']}", json={"role": "admin"}).status_code == 409


def test_deactivated_member_loses_access(owner, make_member):
    accountant = make_member("accountant")
    row = next(m for m in owner.ok("GET", "/users") if m["user_id"] == accountant.user_id)
    owner.ok("PATCH", f"/users/{row['id']}", json={"is_active": False})
    assert accountant.get("/organizations/current").status_code == 403


def test_member_of_one_org_cannot_edit_members_of_another(owner, outsider):
    row = outsider.ok("GET", "/users")[0]
    assert owner.patch(f"/users/{row['id']}", json={"role": "read_only"}).status_code == 404


def test_inviting_an_existing_account_does_not_let_the_inviter_set_its_password(client, owner):
    other = register(client, "someone@gamma.example.com", "Gamma")
    invite = owner.ok(
        "POST", "/users/invitations", json={"email": other.email, "full_name": "S", "role": "read_only"}
    )
    assert invite["invite_url"] is None
    assert login(client, other.email).status_code == 200


def test_seeded_roles_match_the_code_matrix(owner):
    from sqlalchemy import select

    from app.core.db import SessionLocal
    from app.core.permissions import ROLES
    from app.models import RolePermission

    with SessionLocal() as db:
        rows = db.execute(select(RolePermission.role_code, RolePermission.permission_code)).all()
    assert set(map(tuple, rows)) == {(r, p) for r, (_, granted) in ROLES.items() for p in granted}
