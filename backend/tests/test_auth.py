"""Authentication and role-based access control tests."""
import pytest

from app.core.security import create_access_token, decode_access_token, hash_password, verify_password

API = "/api/v1"


def test_password_hashing():
    h = hash_password("S3cret!pass")
    assert h != "S3cret!pass" and h.startswith("$2")
    assert verify_password("S3cret!pass", h)
    assert not verify_password("wrong", h)


def test_token_roundtrip():
    payload = decode_access_token(create_access_token("42", "analyst"))
    assert payload["sub"] == "42" and payload["role"] == "analyst"


def test_login_success_returns_user(client):
    r = client.post(f"{API}/auth/login", data={"username": "admin@test.local", "password": "Admin@Test123"})
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and body["user"]["role"] == "admin"
    assert "password_hash" not in body["user"]


@pytest.mark.parametrize("email,password", [("admin@test.local", "wrong"), ("nobody@test.local", "whatever")])
def test_login_failure_is_generic(client, email, password):
    r = client.post(f"{API}/auth/login", data={"username": email, "password": password})
    assert r.status_code == 401
    assert r.json()["error"]["message"] == "Incorrect email or password"


def test_protected_route_requires_token(client):
    assert client.get(f"{API}/executive/kpis").status_code == 401
    assert client.get(f"{API}/executive/kpis", headers={"Authorization": "Bearer not-a-token"}).status_code == 401


def test_expired_token_rejected(client):
    token = create_access_token("1", "admin", expires_minutes=-1)
    assert client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


@pytest.mark.parametrize("path,allowed", [
    ("/executive/kpis", {"admin", "analyst", "manager"}),
    ("/recommendations", {"admin", "analyst", "manager"}),
    ("/sales/trend", {"admin", "analyst"}),
    ("/customers/summary", {"admin", "analyst"}),
    ("/forecast/scopes", {"admin", "analyst"}),
    ("/etl/runs", {"admin", "analyst"}),
    ("/users", {"admin"}),
])
def test_role_based_access(client, auth, path, allowed):
    for role in ("admin", "analyst", "manager"):
        status = client.get(f"{API}{path}", headers=auth[role]).status_code
        assert status == (200 if role in allowed else 403), (path, role, status)


def test_only_admin_can_upload_or_run_etl(client, auth):
    files = {"file": ("x.csv", b"a,b\n1,2\n", "text/csv")}
    assert client.post(f"{API}/uploads", files=files, headers=auth["analyst"]).status_code == 403
    assert client.post(f"{API}/etl/run", headers=auth["manager"]).status_code == 403
    assert client.post(f"{API}/analytics/refresh", headers=auth["analyst"]).status_code == 403


def test_admin_user_management(client, auth):
    r = client.post(f"{API}/users", headers=auth["admin"],
                    json={"email": "new.analyst@test.local", "full_name": "New Analyst", "role": "analyst", "password": "Password123"})
    assert r.status_code == 201
    uid = r.json()["id"]
    # duplicate email
    r2 = client.post(f"{API}/users", headers=auth["admin"],
                     json={"email": "new.analyst@test.local", "full_name": "Dup", "role": "analyst", "password": "Password123"})
    assert r2.status_code == 409
    # weak password / invalid role rejected by validation
    r3 = client.post(f"{API}/users", headers=auth["admin"],
                     json={"email": "x@test.local", "full_name": "X", "role": "superuser", "password": "short"})
    assert r3.status_code == 422
    # disable the user -> they can no longer log in
    assert client.patch(f"{API}/users/{uid}", headers=auth["admin"], json={"is_active": False}).status_code == 200
    r4 = client.post(f"{API}/auth/login", data={"username": "new.analyst@test.local", "password": "Password123"})
    assert r4.status_code == 401


def test_admin_cannot_demote_self(client, auth):
    me = client.get(f"{API}/auth/me", headers=auth["admin"]).json()
    r = client.patch(f"{API}/users/{me['id']}", headers=auth["admin"], json={"role": "manager"})
    assert r.status_code == 409
