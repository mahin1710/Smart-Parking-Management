import pytest


async def login(client, email: str, password: str = "ParkFlow@2026!"):
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_parking_inventory_crud_filtering_sorting_pagination_and_history(client):
    admin = await login(client, "admin@dhakametro.bd")
    customer = await login(client, "customer@dhakametro.bd")

    admin_hdrs = {"Authorization": f"Bearer {admin['access_token']}"}
    cust_hdrs = {"Authorization": f"Bearer {customer['access_token']}"}

    # 1. Categories loaded from backend
    cats = await client.get("/api/v1/parking/categories", headers=admin_hdrs)
    assert cats.status_code == 200
    slot_codes = {c["code"] for c in cats.json()["slot_categories"]}
    assert {"STANDARD", "COMPACT", "LARGE_VEHICLE", "MOTORCYCLE", "EV_CHARGING", "ACCESSIBLE"}.issubset(slot_codes)

    # 2. Customer cannot create locations, floors, zones, or slots
    assert (
        await client.post(
            "/api/v1/parking/locations",
            headers=cust_hdrs,
            json={"name": "Unauthorized", "code": "UNAUTH-1", "address": "Dhaka"},
        )
    ).status_code == 403

    # 3. Admin creates location, floor, zone, and slots
    loc_resp = await client.post(
        "/api/v1/parking/locations",
        headers=admin_hdrs,
        json={
            "name": "Banani Tower Garage",
            "code": "DHK-BAN-99",
            "address": "Road 11, Banani, Dhaka",
            "total_capacity": 40,
            "operating_hours_json": {"open": "07:00", "close": "23:00"},
        },
    )
    assert loc_resp.status_code == 201, loc_resp.text
    loc_id = loc_resp.json()["id"]

    # Update operating hours & availability
    patch_loc = await client.patch(
        f"/api/v1/parking/locations/{loc_id}",
        headers=admin_hdrs,
        json={"operating_hours_json": {"open": "06:00", "close": "23:59"}, "is_active": True},
    )
    assert patch_loc.status_code == 200
    assert patch_loc.json()["operating_hours_json"]["open"] == "06:00"

    floor_resp = await client.post(
        "/api/v1/parking/floors",
        headers=admin_hdrs,
        json={"location_id": loc_id, "name": "Level 1", "level_number": 1, "sort_order": 1},
    )
    assert floor_resp.status_code == 201
    floor_id = floor_resp.json()["id"]

    zone_resp = await client.post(
        "/api/v1/parking/zones",
        headers=admin_hdrs,
        json={"location_id": loc_id, "floor_id": floor_id, "name": "EV Zone", "code": "EVZ", "zone_type": "EV"},
    )
    assert zone_resp.status_code == 201
    zone_id = zone_resp.json()["id"]

    # Create 3 slots with different categories & rates
    s1 = await client.post(
        "/api/v1/parking/slots",
        headers=admin_hdrs,
        json={
            "location_id": loc_id,
            "floor_id": floor_id,
            "zone_id": zone_id,
            "slot_number": "EV-01",
            "slot_type": "EV_CHARGING",
            "base_hourly_rate": 120,
        },
    )
    assert s1.status_code == 201
    slot_id = s1.json()["id"]

    # Duplicate slot_number rejected with 409
    dup = await client.post(
        "/api/v1/parking/slots",
        headers=admin_hdrs,
        json={
            "location_id": loc_id,
            "floor_id": floor_id,
            "zone_id": zone_id,
            "slot_number": "EV-01",
            "slot_type": "STANDARD",
            "base_hourly_rate": 50,
        },
    )
    assert dup.status_code == 409

    # Invalid category rejected with 400
    bad_cat = await client.post(
        "/api/v1/parking/slots",
        headers=admin_hdrs,
        json={
            "location_id": loc_id,
            "floor_id": floor_id,
            "zone_id": zone_id,
            "slot_number": "EV-02",
            "slot_type": "SPACESHIP",
            "base_hourly_rate": 50,
        },
    )
    assert bad_cat.status_code == 400

    await client.post(
        "/api/v1/parking/slots",
        headers=admin_hdrs,
        json={
            "location_id": loc_id,
            "floor_id": floor_id,
            "zone_id": zone_id,
            "slot_number": "STD-01",
            "slot_type": "STANDARD",
            "base_hourly_rate": 60,
        },
    )

    # 4. Filtering, sorting, and pagination
    paged = await client.get(
        f"/api/v1/parking/locations/{loc_id}/slots/paged",
        headers=admin_hdrs,
        params={"floor_id": floor_id, "zone_id": zone_id, "sort_by": "base_hourly_rate", "sort_order": "desc", "page": 1, "page_size": 1},
    )
    assert paged.status_code == 200
    pdata = paged.json()
    assert pdata["total"] == 2
    assert len(pdata["items"]) == 1
    assert pdata["items"][0]["slot_number"] == "EV-01"
    assert pdata["items"][0]["effective_status"] == "AVAILABLE"

    # 5. Disable slot & verify effective_status becomes INACTIVE
    disable = await client.patch(
        f"/api/v1/parking/slots/{slot_id}",
        headers=admin_hdrs,
        json={"is_active": False, "slot_type": "ACCESSIBLE"},
    )
    assert disable.status_code == 200
    assert disable.json()["is_active"] is False
    assert disable.json()["slot_type"] == "ACCESSIBLE"

    filtered_inactive = await client.get(
        f"/api/v1/parking/locations/{loc_id}/slots/paged",
        headers=admin_hdrs,
        params={"status": "INACTIVE"},
    )
    assert filtered_inactive.status_code == 200
    assert filtered_inactive.json()["total"] == 1

    # 6. Slot history endpoint
    hist = await client.get(f"/api/v1/parking/slots/{slot_id}/history", headers=admin_hdrs)
    assert hist.status_code == 200
    assert hist.json()["slot_number"] == "EV-01"

