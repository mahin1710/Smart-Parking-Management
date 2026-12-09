import pytest


async def login(client, email: str, password: str = "ParkFlow@2026!"):
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "email,expected_role",
    [
        ("superadmin@parkflow.io", "PLATFORM_SUPER_ADMIN"),
        ("owner@dhakametro.bd", "PARKING_BUSINESS_OWNER"),
        ("admin@dhakametro.bd", "ORGANIZATION_ADMIN"),
        ("manager@dhakametro.bd", "LOCATION_MANAGER"),
        ("finance@dhakametro.bd", "FINANCE_MANAGER"),
        ("gate@dhakametro.bd", "GATE_OPERATOR"),
        ("security@dhakametro.bd", "SECURITY_STAFF"),
        ("customer@dhakametro.bd", "CUSTOMER"),
    ],
)
async def test_all_eight_roles_authenticate_and_have_me_permissions(client, email, expected_role):
    tokens = await login(client, email)
    assert tokens["active_role"] == expected_role

    me = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me.status_code == 200
    data = me.json()
    assert data["active_role"] == expected_role
    assert isinstance(data["permissions"], list)
    assert len(data["permissions"]) > 0


@pytest.mark.asyncio
async def test_role_permission_boundaries_and_cross_tenant_isolation(client):
    super_admin = await login(client, "superadmin@parkflow.io")
    owner = await login(client, "owner@dhakametro.bd")
    admin = await login(client, "admin@dhakametro.bd")
    manager = await login(client, "manager@dhakametro.bd")
    finance = await login(client, "finance@dhakametro.bd")
    gate = await login(client, "gate@dhakametro.bd")
    security = await login(client, "security@dhakametro.bd")
    customer = await login(client, "customer@dhakametro.bd")
    ctg_owner = await login(client, "owner@portcity.bd")

    def hdr(tok):
        return {"Authorization": f"Bearer {tok['access_token']}"}

    # Super Admin can inspect Port City tenant via X-Organization-Id
    sa_ctg = await client.get(
        "/api/v1/parking/locations",
        headers={
            "Authorization": f"Bearer {super_admin['access_token']}",
            "X-Organization-Id": ctg_owner["active_organization_id"],
        },
    )
    assert sa_ctg.status_code == 200

    # Dhaka Owner cannot cross into Port City tenant
    cross = await client.get(
        "/api/v1/parking/locations",
        headers={
            "Authorization": f"Bearer {owner['access_token']}",
            "X-Organization-Id": ctg_owner["active_organization_id"],
        },
    )
    assert cross.status_code == 403

    # Organization Admin can read org users; Location Manager, Finance, Gate, Security, Customer cannot
    assert (await client.get("/api/v1/organizations/users", headers=hdr(admin))).status_code == 200
    for denied in (manager, finance, gate, security, customer):
        assert (await client.get("/api/v1/organizations/users", headers=hdr(denied))).status_code == 403

    # Finance Manager can access analytics & payments, but cannot register hardware devices
    assert (await client.get("/api/v1/analytics/dashboard", headers=hdr(finance))).status_code == 200
    assert (await client.get("/api/v1/payments", headers=hdr(finance))).status_code == 200
    assert (
        await client.post(
            "/api/v1/hardware/devices",
            headers=hdr(finance),
            json={"location_id": owner["active_organization_id"], "name": "Test", "device_code": "DEV-X", "device_type": "QR_SCANNER"},
        )
    ).status_code == 403

    # Security Staff can read audit logs & gate logs, but cannot operate manual gate
    assert (await client.get("/api/v1/analytics/audit-logs", headers=hdr(security))).status_code == 200
    assert (await client.get("/api/v1/reservations/gate/logs", headers=hdr(security))).status_code == 200
    locs = (await client.get("/api/v1/parking/locations", headers=hdr(security))).json()
    assert (
        await client.post(
            "/api/v1/reservations/gate/manual-open",
            headers=hdr(security),
            json={"location_id": locs[0]["id"], "reason": "Security should not override"},
        )
    ).status_code == 403

    # Gate Operator can read gate logs, cannot read analytics
    assert (await client.get("/api/v1/reservations/gate/logs", headers=hdr(gate))).status_code == 200
    assert (await client.get("/api/v1/analytics/dashboard", headers=hdr(gate))).status_code == 403

    # Customer cannot read analytics or gate logs
    assert (await client.get("/api/v1/analytics/dashboard", headers=hdr(customer))).status_code == 403
    assert (await client.get("/api/v1/reservations/gate/logs", headers=hdr(customer))).status_code == 403


@pytest.mark.asyncio
async def test_forgot_reset_password_email_verification_and_sessions(client):
    # Register a fresh customer
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "authflow.user@dhakametro.bd",
            "password": "InitialPassword@123",
            "full_name": "Auth Flow User",
            "organization_slug": "dhaka-metro",
        },
    )
    assert reg.status_code == 201, reg.text
    tok = reg.json()
    hdrs = {"Authorization": f"Bearer {tok['access_token']}"}

    # Verify email flow
    resend = await client.post("/api/v1/auth/resend-verification", headers=hdrs)
    assert resend.status_code == 200
    ver_token = resend.json()["dev_verification_token"]
    assert ver_token

    verify = await client.post("/api/v1/auth/verify-email", json={"token": ver_token})
    assert verify.status_code == 200

    me = await client.get("/api/v1/auth/me", headers=hdrs)
    assert me.status_code == 200
    assert me.json()["is_email_verified"] is True

    # Session listing
    sessions = await client.get("/api/v1/auth/sessions", headers=hdrs)
    assert sessions.status_code == 200
    assert len(sessions.json()) >= 1

    # Forgot password for unknown email returns same generic 200 (no enumeration)
    unknown_forgot = await client.post("/api/v1/auth/forgot-password", json={"email": "nobody@unknown.example"})
    assert unknown_forgot.status_code == 200
    assert unknown_forgot.json()["dev_reset_token"] is None

    # Forgot password for real user & reset password
    forgot = await client.post("/api/v1/auth/forgot-password", json={"email": "authflow.user@dhakametro.bd"})
    assert forgot.status_code == 200
    reset_tok = forgot.json()["dev_reset_token"]
    assert reset_tok

    reset = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_tok, "new_password": "NewStrongPassword@456"},
    )
    assert reset.status_code == 200

    # Old refresh token must now be revoked
    old_refresh = await client.post("/api/v1/auth/refresh", json={"refresh_token": tok["refresh_token"]})
    assert old_refresh.status_code == 401

    # New password works
    new_login = await login(client, "authflow.user@dhakametro.bd", "NewStrongPassword@456")
    new_hdrs = {"Authorization": f"Bearer {new_login['access_token']}"}

    # Logout all revokes active session
    logout_all = await client.post("/api/v1/auth/logout-all", headers=new_hdrs)
    assert logout_all.status_code == 200
    after_logout = await client.post("/api/v1/auth/refresh", json={"refresh_token": new_login["refresh_token"]})
    assert after_logout.status_code == 401

