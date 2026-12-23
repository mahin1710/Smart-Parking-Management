import pytest
from httpx import AsyncClient


async def _login(client: AsyncClient, email: str, password: str = "ParkFlow@2026!") -> dict[str, str]:
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_business_onboarding_trial_profile_and_verification(client: AsyncClient):
    # 1. Public self-serve business onboarding with STARTER 14-day trial
    onboard_res = await client.post(
        "/api/v1/organizations/onboard",
        json={
            "business_name": "Sylhet Skyline Parking",
            "slug": "sylhet-skyline",
            "owner_full_name": "Tariq Rahman",
            "owner_email": "tariq@sylhetskyline.bd",
            "owner_password": "StrongPassword@123!",
            "plan_code": "STARTER",
            "legal_name": "Sylhet Skyline Parking Pvt Ltd",
            "registration_number": "REG-SYL-2026-009",
            "tax_id": "TIN-554433221",
            "contact_phone": "+8801700001122",
            "address": "Zindabazar Main Road",
            "city": "Sylhet",
            "start_trial": True,
        },
    )
    assert onboard_res.status_code == 201, onboard_res.text
    data = onboard_res.json()
    org_id = data["organization"]["id"]
    assert data["organization"]["status"] == "TRIAL"
    assert data["organization"]["verification_status"] == "PENDING"
    assert data["subscription"]["status"] == "TRIAL"
    assert data["invoice"]["status"] == "PAID"
    assert float(data["invoice"]["amount"]) == 0.0

    # 2. New owner can log in and update business profile
    owner_headers = await _login(client, "tariq@sylhetskyline.bd", "StrongPassword@123!")
    patch_res = await client.patch(
        "/api/v1/organizations/current",
        headers=owner_headers,
        json={"city": "Sylhet Metro", "contact_email": "billing@sylhetskyline.bd"},
    )
    assert patch_res.status_code == 200, patch_res.text
    assert patch_res.json()["city"] == "Sylhet Metro"

    # 3. Owner cannot self-verify business
    forbid_verify = await client.patch(
        f"/api/v1/organizations/{org_id}/verification",
        headers=owner_headers,
        json={"verification_status": "VERIFIED"},
    )
    assert forbid_verify.status_code == 403

    # 4. Platform Super Admin can verify business & inspect platform dashboard
    super_headers = await _login(client, "superadmin@parkflow.io")
    verify_res = await client.patch(
        f"/api/v1/organizations/{org_id}/verification",
        headers=super_headers,
        json={"verification_status": "VERIFIED", "notes": "Trade license verified"},
    )
    assert verify_res.status_code == 200, verify_res.text
    assert verify_res.json()["verification_status"] == "VERIFIED"
    assert verify_res.json()["verified_at"] is not None

    overview_res = await client.get("/api/v1/organizations/platform/subscriptions", headers=super_headers)
    assert overview_res.status_code == 200, overview_res.text
    overview = overview_res.json()
    assert overview["total_organizations"] >= 3
    assert any(t["organization"]["slug"] == "sylhet-skyline" for t in overview["tenants"])


@pytest.mark.asyncio
async def test_subscription_lifecycle_plans_invoices_and_quota_preservation(client: AsyncClient):
    super_headers = await _login(client, "superadmin@parkflow.io")

    # 1. Super Admin creates a configurable plan with tight limits to test quota enforcement
    plan_res = await client.post(
        "/api/v1/organizations/plans",
        headers=super_headers,
        json={
            "name": "Micro Pilot",
            "code": "MICRO_PILOT",
            "monthly_price": "990.00",
            "max_locations": 1,
            "max_slots": 2,
            "max_staff": 1,
            "max_devices": 1,
            "trial_days": 7,
        },
    )
    assert plan_res.status_code == 201, plan_res.text
    micro_plan_id = plan_res.json()["id"]

    # 2. Onboard a new tenant on MICRO_PILOT
    onboard_res = await client.post(
        "/api/v1/organizations/onboard",
        json={
            "business_name": "Quota Test Parking",
            "slug": "quota-test-org",
            "owner_full_name": "Nadia Karim",
            "owner_email": "nadia@quotatest.bd",
            "owner_password": "StrongPassword@123!",
            "plan_code": "MICRO_PILOT",
            "start_trial": True,
        },
    )
    assert onboard_res.status_code == 201, onboard_res.text
    org_id = onboard_res.json()["organization"]["id"]
    owner_headers = await _login(client, "nadia@quotatest.bd", "StrongPassword@123!")

    # 3. Create 1 location (within max_locations=1) -> succeeds
    loc1_res = await client.post(
        "/api/v1/parking/locations",
        headers=owner_headers,
        json={"name": "Main Lot", "code": "MAIN1", "city": "Dhaka", "address": "Banani 11"},
    )
    assert loc1_res.status_code == 201, loc1_res.text
    loc1_id = loc1_res.json()["id"]

    # 4. Creating 2nd location exceeds max_locations=1 -> 403 SUBSCRIPTION_QUOTA_EXCEEDED
    loc2_res = await client.post(
        "/api/v1/parking/locations",
        headers=owner_headers,
        json={"name": "Second Lot", "code": "MAIN2", "city": "Dhaka", "address": "Banani 12"},
    )
    assert loc2_res.status_code == 403
    assert loc2_res.json()["detail"]["code"] == "SUBSCRIPTION_QUOTA_EXCEEDED"

    # 5. Create floor + zone + 2 slots (max_slots=2) -> 3rd slot blocked
    floor_res = await client.post(
        "/api/v1/parking/floors",
        headers=owner_headers,
        json={"location_id": loc1_id, "name": "Ground", "floor_number": 0},
    )
    assert floor_res.status_code == 201, floor_res.text
    floor_id = floor_res.json()["id"]

    zone_res = await client.post(
        "/api/v1/parking/zones",
        headers=owner_headers,
        json={"location_id": loc1_id, "floor_id": floor_id, "name": "Zone A", "code": "ZA"},
    )
    assert zone_res.status_code == 201, zone_res.text
    zone_id = zone_res.json()["id"]

    for idx in (1, 2):
        s_res = await client.post(
            "/api/v1/parking/slots",
            headers=owner_headers,
            json={
                "location_id": loc1_id,
                "floor_id": floor_id,
                "zone_id": zone_id,
                "slot_number": f"A-{idx}",
                "slot_type": "STANDARD",
            },
        )
        assert s_res.status_code == 201, s_res.text

    s3_res = await client.post(
        "/api/v1/parking/slots",
        headers=owner_headers,
        json={
            "location_id": loc1_id,
            "floor_id": floor_id,
            "zone_id": zone_id,
            "slot_number": "A-3",
            "slot_type": "STANDARD",
        },
    )
    assert s3_res.status_code == 403
    assert s3_res.json()["detail"]["code"] == "SUBSCRIPTION_QUOTA_EXCEEDED"

    # 6. Activate & renew subscription -> generates paid invoices
    act_res = await client.post(
        "/api/v1/organizations/current/subscription/activate",
        headers=owner_headers,
        json={"gateway_ref": "SSL-TEST-1001"},
    )
    assert act_res.status_code == 200, act_res.text
    assert act_res.json()["subscription"]["status"] == "ACTIVE"

    ren_res = await client.post(
        "/api/v1/organizations/current/subscription/renew",
        headers=owner_headers,
        json={"months": 1, "gateway_ref": "SSL-TEST-1002"},
    )
    assert ren_res.status_code == 200, ren_res.text
    assert len(ren_res.json()["invoices"]) >= 3

    # 7. Upgrade to BUSINESS plan -> 2nd location now succeeds!
    plans_res = await client.get("/api/v1/organizations/plans")
    business_plan = next(p for p in plans_res.json() if p["code"] == "BUSINESS")
    upg_res = await client.post(
        "/api/v1/organizations/current/subscription/change-plan",
        headers=owner_headers,
        json={"plan_id": business_plan["id"]},
    )
    assert upg_res.status_code == 200, upg_res.text
    assert upg_res.json()["plan"]["code"] == "BUSINESS"

    loc2_ok = await client.post(
        "/api/v1/parking/locations",
        headers=owner_headers,
        json={"name": "Second Lot", "code": "MAIN2", "city": "Dhaka", "address": "Banani 12"},
    )
    assert loc2_ok.status_code == 201, loc2_ok.text

    # 8. Downgrade back to MICRO_PILOT -> existing 2 locations & 2 slots are NEVER deleted!
    down_res = await client.post(
        "/api/v1/organizations/current/subscription/change-plan",
        headers=owner_headers,
        json={"plan_id": micro_plan_id},
    )
    assert down_res.status_code == 200, down_res.text
    assert down_res.json()["usage"]["locations"] == 2
    assert down_res.json()["usage"]["slots"] == 2

    # Existing locations remain readable
    locs_list = await client.get("/api/v1/parking/locations", headers=owner_headers)
    assert locs_list.status_code == 200
    assert len(locs_list.json()) == 2

    # 9. Expire subscription -> creating new resources blocked, existing data still preserved
    exp_res = await client.post(f"/api/v1/organizations/{org_id}/subscription/expire", headers=super_headers)
    assert exp_res.status_code == 200
    assert exp_res.json()["status"] == "EXPIRED"

    blocked_after_expire = await client.post(
        "/api/v1/parking/locations",
        headers=owner_headers,
        json={"name": "Third Lot", "code": "MAIN3", "city": "Dhaka", "address": "Banani 13"},
    )
    assert blocked_after_expire.status_code == 403
    assert blocked_after_expire.json()["detail"]["code"] == "SUBSCRIPTION_INACTIVE"

    locs_still_there = await client.get("/api/v1/parking/locations", headers=owner_headers)
    assert locs_still_there.status_code == 200
    assert len(locs_still_there.json()) == 2
