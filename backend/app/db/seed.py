import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import select

from app.core.security import hash_password, hash_token, sign_qr_token, generate_secure_token
from app.db.session import AsyncSessionLocal
from app.models.auth import OrganizationMembership, User
from app.models.enums import (
    BookingType,
    BusinessVerificationStatus,
    HardwareDeviceStatus,
    HardwareDeviceType,
    InvoiceStatus,
    OccupancyStatus,
    OrganizationStatus,
    PaymentGateway,
    PaymentStatus,
    QRTicketStatus,
    ReservationStatus,
    SlotType,
    SubscriptionStatus,
    UserRole,
)
from app.models.hardware import AuditLog, HardwareDevice, Notification
from app.models.organization import Organization, Subscription, SubscriptionInvoice, SubscriptionPlan
from app.models.parking import (
    ParkingFloor,
    ParkingLocation,
    ParkingSlot,
    ParkingZone,
    PricingPolicy,
)
from app.models.payment import Payment
from app.models.reservation import QRTicket, Reservation, Vehicle


async def seed_data() -> None:
    async with AsyncSessionLocal() as db:
        existing = await db.execute(select(SubscriptionPlan).limit(1))
        if existing.scalar_one_or_none():
            print("Seed data already exists. Skipping.")
            return

        now_utc = datetime.now(timezone.utc)

        # 1. Subscription Plans (configurable SaaS examples)
        starter = SubscriptionPlan(
            name="Starter",
            code="STARTER",
            monthly_price=Decimal("2900.00"),
            max_locations=1,
            max_slots=50,
            max_staff=3,
            max_devices=4,
            trial_days=14,
            features_json={"reporting": "basic", "sslcommerz": True, "websockets": True},
        )
        business = SubscriptionPlan(
            name="Business",
            code="BUSINESS",
            monthly_price=Decimal("7900.00"),
            max_locations=5,
            max_slots=500,
            max_staff=20,
            max_devices=25,
            trial_days=14,
            features_json={
                "reporting": "advanced",
                "qr_ticket_management": True,
                "sslcommerz": True,
                "websockets": True,
            },
        )
        enterprise = SubscriptionPlan(
            name="Enterprise",
            code="ENTERPRISE",
            monthly_price=Decimal("19900.00"),
            max_locations=25,
            max_slots=5000,
            max_staff=100,
            max_devices=200,
            trial_days=14,
            features_json={
                "reporting": "advanced_analytics",
                "qr_ticket_management": True,
                "hardware_integrations": True,
                "priority_support": True,
                "custom_config": True,
                "sslcommerz": True,
                "websockets": True,
            },
        )
        db.add_all([starter, business, enterprise])
        await db.flush()

        # 2. Organizations (Multi-Tenant)
        org_dhaka = Organization(
            name="Dhaka Metro Parking Ltd.",
            slug="dhaka-metro",
            plan_id=enterprise.id,
            status=OrganizationStatus.ACTIVE.value,
            timezone="Asia/Dhaka",
            currency="BDT",
            hold_ttl_minutes=10,
            grace_period_minutes=15,
            no_show_minutes=60,
            legal_name="Dhaka Metro Parking Services Ltd.",
            registration_number="REG-DHK-2024-8812",
            tax_id="TIN-992837461",
            contact_email="billing@dhakametropark.com",
            contact_phone="+8801711000100",
            address="Plot 14, Gulshan Avenue, Dhaka 1212",
            city="Dhaka",
            country="Bangladesh",
            verification_status=BusinessVerificationStatus.VERIFIED.value,
            verified_at=now_utc - timedelta(days=30),
        )
        org_chittagong = Organization(
            name="Port City Mall Parking",
            slug="port-city-mall",
            plan_id=business.id,
            status=OrganizationStatus.ACTIVE.value,
            timezone="Asia/Dhaka",
            currency="BDT",
            hold_ttl_minutes=10,
            grace_period_minutes=15,
            no_show_minutes=45,
            legal_name="Port City Mall Operations Ltd.",
            registration_number="REG-CTG-2025-1140",
            tax_id="TIN-774829102",
            contact_email="ops@portcitymall.com",
            contact_phone="+8801811000200",
            address="GEC Circle, Nasirabad, Chattogram",
            city="Chattogram",
            country="Bangladesh",
            verification_status=BusinessVerificationStatus.VERIFIED.value,
            verified_at=now_utc - timedelta(days=15),
        )
        db.add_all([org_dhaka, org_chittagong])
        await db.flush()

        # 2b. Active Subscriptions & Initial Invoices
        sub_dhaka = Subscription(
            organization_id=org_dhaka.id,
            plan_id=enterprise.id,
            status=SubscriptionStatus.ACTIVE.value,
            current_period_start=now_utc - timedelta(days=10),
            current_period_end=now_utc + timedelta(days=20),
            auto_renew=True,
        )
        sub_ctg = Subscription(
            organization_id=org_chittagong.id,
            plan_id=business.id,
            status=SubscriptionStatus.ACTIVE.value,
            current_period_start=now_utc - timedelta(days=5),
            current_period_end=now_utc + timedelta(days=25),
            auto_renew=True,
        )
        db.add_all([sub_dhaka, sub_ctg])
        await db.flush()

        inv_dhaka = SubscriptionInvoice(
            organization_id=org_dhaka.id,
            subscription_id=sub_dhaka.id,
            plan_id=enterprise.id,
            invoice_number="INV-DHK-2026-0001",
            amount=enterprise.monthly_price,
            currency="BDT",
            status=InvoiceStatus.PAID.value,
            billing_period_start=sub_dhaka.current_period_start,
            billing_period_end=sub_dhaka.current_period_end,
            due_at=sub_dhaka.current_period_start + timedelta(days=7),
            paid_at=sub_dhaka.current_period_start,
            gateway_ref="SSL-SUB-DHK-001",
            notes="Initial Enterprise monthly subscription",
        )
        inv_ctg = SubscriptionInvoice(
            organization_id=org_chittagong.id,
            subscription_id=sub_ctg.id,
            plan_id=business.id,
            invoice_number="INV-CTG-2026-0001",
            amount=business.monthly_price,
            currency="BDT",
            status=InvoiceStatus.PAID.value,
            billing_period_start=sub_ctg.current_period_start,
            billing_period_end=sub_ctg.current_period_end,
            due_at=sub_ctg.current_period_start + timedelta(days=7),
            paid_at=sub_ctg.current_period_start,
            gateway_ref="SSL-SUB-CTG-001",
            notes="Initial Business monthly subscription",
        )
        db.add_all([inv_dhaka, inv_ctg])
        await db.flush()

        # 3. Users (All 8 Roles)
        pw = hash_password("ParkFlow@2026!")
        users_spec = [
            ("superadmin@parkflow.io", "Tariq Rahman", True, None, UserRole.PLATFORM_SUPER_ADMIN.value),
            ("owner@dhakametro.bd", "Nadia Islam", False, org_dhaka.id, UserRole.PARKING_BUSINESS_OWNER.value),
            ("admin@dhakametro.bd", "Kamrul Hasan", False, org_dhaka.id, UserRole.ORGANIZATION_ADMIN.value),
            ("manager@dhakametro.bd", "Farhana Akter", False, org_dhaka.id, UserRole.LOCATION_MANAGER.value),
            ("finance@dhakametro.bd", "Mahmudul Haque", False, org_dhaka.id, UserRole.FINANCE_MANAGER.value),
            ("gate@dhakametro.bd", "Rafiq Uddin", False, org_dhaka.id, UserRole.GATE_OPERATOR.value),
            ("security@dhakametro.bd", "Sajjad Hossain", False, org_dhaka.id, UserRole.SECURITY_STAFF.value),
            ("customer@dhakametro.bd", "Arif Chowdhury", False, org_dhaka.id, UserRole.CUSTOMER.value),
            ("owner@portcity.bd", "Zahirul Alam", False, org_chittagong.id, UserRole.PARKING_BUSINESS_OWNER.value),
            ("customer@portcity.bd", "Mehnaz Karim", False, org_chittagong.id, UserRole.CUSTOMER.value),
        ]

        created_users: dict[str, User] = {}
        for email, full_name, is_super, org_id, role in users_spec:
            u = User(
                email=email,
                password_hash=pw,
                full_name=full_name,
                phone="+8801700000000",
                is_active=True,
                is_super_admin=is_super,
            )
            db.add(u)
            await db.flush()
            created_users[email] = u
            if org_id:
                db.add(
                    OrganizationMembership(
                        organization_id=org_id,
                        user_id=u.id,
                        role=role,
                        assigned_location_ids=[],
                        is_active=True,
                    )
                )

        # 4. Locations, Floors, Zones, Slots for Dhaka Metro
        loc1 = ParkingLocation(
            organization_id=org_dhaka.id,
            name="Gulshan Avenue Plaza",
            code="DHK-GUL-01",
            address="Plot 42, Gulshan Avenue, Dhaka 1212",
            city="Dhaka",
            country="Bangladesh",
            latitude=23.7925,
            longitude=90.4078,
            total_capacity=18,
            operating_hours_json={"open": "00:00", "close": "23:59", "is_24_7": True},
        )
        loc2 = ParkingLocation(
            organization_id=org_dhaka.id,
            name="Banani Corporate Hub",
            code="DHK-BAN-02",
            address="Road 11, Banani, Dhaka 1213",
            city="Dhaka",
            country="Bangladesh",
            latitude=23.7937,
            longitude=90.4066,
            total_capacity=8,
            operating_hours_json={"open": "06:00", "close": "23:00", "is_24_7": False},
        )
        loc_ctg = ParkingLocation(
            organization_id=org_chittagong.id,
            name="GEC Circle Mall Garage",
            code="CTG-GEC-01",
            address="CDA Avenue, GEC Circle, Chattogram",
            city="Chattogram",
            country="Bangladesh",
            latitude=22.3590,
            longitude=91.8215,
            total_capacity=6,
            operating_hours_json={"open": "08:00", "close": "23:00", "is_24_7": False},
        )
        db.add_all([loc1, loc2, loc_ctg])
        await db.flush()

        # Floors & Zones for loc1
        f_b1 = ParkingFloor(
            organization_id=org_dhaka.id, location_id=loc1.id, name="Basement 1", level_number=-1, sort_order=1
        )
        f_g = ParkingFloor(
            organization_id=org_dhaka.id, location_id=loc1.id, name="Ground Level", level_number=0, sort_order=2
        )
        f_b2 = ParkingFloor(
            organization_id=org_dhaka.id, location_id=loc2.id, name="Level 1", level_number=1, sort_order=1
        )
        f_ctg = ParkingFloor(
            organization_id=org_chittagong.id, location_id=loc_ctg.id, name="Level P1", level_number=1, sort_order=1
        )
        db.add_all([f_b1, f_g, f_b2, f_ctg])
        await db.flush()

        z_a = ParkingZone(
            organization_id=org_dhaka.id, location_id=loc1.id, floor_id=f_b1.id, name="Zone A - Standard & EV", code="Z-A"
        )
        z_b = ParkingZone(
            organization_id=org_dhaka.id, location_id=loc1.id, floor_id=f_g.id, name="Zone B - VIP & Accessible", code="Z-B"
        )
        z_ban = ParkingZone(
            organization_id=org_dhaka.id, location_id=loc2.id, floor_id=f_b2.id, name="Main Deck", code="Z-MAIN"
        )
        z_ctg = ParkingZone(
            organization_id=org_chittagong.id, location_id=loc_ctg.id, floor_id=f_ctg.id, name="Mall Deck", code="Z-MALL"
        )
        db.add_all([z_a, z_b, z_ban, z_ctg])
        await db.flush()

        slot_types_cycle = [
            SlotType.STANDARD.value,
            SlotType.STANDARD.value,
            SlotType.COMPACT.value,
            SlotType.EV_CHARGING.value,
            SlotType.LARGE_VEHICLE.value,
            SlotType.MOTORCYCLE.value,
            SlotType.ACCESSIBLE.value,
        ]
        rate_map = {
            SlotType.STANDARD.value: Decimal("60.00"),
            SlotType.COMPACT.value: Decimal("50.00"),
            SlotType.EV_CHARGING.value: Decimal("110.00"),
            SlotType.LARGE_VEHICLE.value: Decimal("90.00"),
            SlotType.MOTORCYCLE.value: Decimal("25.00"),
            SlotType.ACCESSIBLE.value: Decimal("50.00"),
        }

        loc1_slots: list[ParkingSlot] = []
        for idx in range(1, 13):
            st = slot_types_cycle[(idx - 1) % len(slot_types_cycle)]
            slot = ParkingSlot(
                organization_id=org_dhaka.id,
                location_id=loc1.id,
                floor_id=f_b1.id,
                zone_id=z_a.id,
                slot_number=f"A-{idx:02d}",
                slot_type=st,
                base_hourly_rate=rate_map[st],
                occupancy_status=OccupancyStatus.OCCUPIED.value if idx == 1 else OccupancyStatus.VACANT.value,
            )
            loc1_slots.append(slot)
            db.add(slot)

        for idx in range(1, 7):
            st = SlotType.ACCESSIBLE.value if idx == 1 else SlotType.STANDARD.value
            slot = ParkingSlot(
                organization_id=org_dhaka.id,
                location_id=loc1.id,
                floor_id=f_g.id,
                zone_id=z_b.id,
                slot_number=f"B-{idx:02d}",
                slot_type=st,
                base_hourly_rate=rate_map[st],
            )
            loc1_slots.append(slot)
            db.add(slot)

        for idx in range(1, 9):
            db.add(
                ParkingSlot(
                    organization_id=org_dhaka.id,
                    location_id=loc2.id,
                    floor_id=f_b2.id,
                    zone_id=z_ban.id,
                    slot_number=f"BN-{idx:02d}",
                    slot_type=SlotType.STANDARD.value,
                    base_hourly_rate=Decimal("70.00"),
                )
            )

        for idx in range(1, 7):
            db.add(
                ParkingSlot(
                    organization_id=org_chittagong.id,
                    location_id=loc_ctg.id,
                    floor_id=f_ctg.id,
                    zone_id=z_ctg.id,
                    slot_number=f"CG-{idx:02d}",
                    slot_type=SlotType.STANDARD.value,
                    base_hourly_rate=Decimal("40.00"),
                )
            )

        # 5. Pricing Policies
        for st, rate in rate_map.items():
            db.add(
                PricingPolicy(
                    organization_id=org_dhaka.id,
                    location_id=loc1.id,
                    name=f"Gulshan {st.replace('_', ' ').title()} Policy",
                    slot_type=st,
                    base_hourly_rate=rate,
                    peak_multiplier=Decimal("1.25"),
                    peak_start_hour=9,
                    peak_end_hour=18,
                    weekend_multiplier=Decimal("1.10"),
                    daily_max_cap=rate * Decimal("10"),
                    overstay_hourly_rate=rate * Decimal("1.5"),
                    grace_minutes=15,
                )
            )

        # 6. Hardware Devices
        dev_scanner = HardwareDevice(
            organization_id=org_dhaka.id,
            location_id=loc1.id,
            name="Gulshan Entry QR Scanner #1",
            device_code="DEV-GUL-QR-01",
            device_type=HardwareDeviceType.QR_SCANNER.value,
            secret_hash=hash_token("dev-secret-gul-qr-01"),
            status=HardwareDeviceStatus.ONLINE.value,
            last_seen_at=datetime.now(timezone.utc),
            firmware_version="v2.4.1",
        )
        dev_barrier = HardwareDevice(
            organization_id=org_dhaka.id,
            location_id=loc1.id,
            name="Gulshan Main Barrier Gate #1",
            device_code="DEV-GUL-GATE-01",
            device_type=HardwareDeviceType.BARRIER_GATE.value,
            secret_hash=hash_token("dev-secret-gul-gate-01"),
            status=HardwareDeviceStatus.ONLINE.value,
            last_seen_at=datetime.now(timezone.utc),
            firmware_version="v3.1.0",
        )
        db.add_all([dev_scanner, dev_barrier])
        await db.flush()

        # 7. Sample Vehicle, Active Reservation, Payment & QR Ticket
        customer = created_users["customer@dhakametro.bd"]
        vehicle = Vehicle(
            organization_id=org_dhaka.id,
            user_id=customer.id,
            license_plate="DHK-METRO-GA-12-3456",
            vehicle_type=SlotType.STANDARD.value,
            make_model="Toyota Corolla Cross",
            color="Pearl White",
        )
        db.add(vehicle)
        await db.flush()

        now = datetime.now(timezone.utc)
        res = Reservation(
            organization_id=org_dhaka.id,
            location_id=loc1.id,
            slot_id=loc1_slots[1].id,
            customer_id=customer.id,
            vehicle_id=vehicle.id,
            booking_reference="PF-DHK-100001",
            booking_type=BookingType.ONLINE.value,
            status=ReservationStatus.RESERVED.value,
            start_time=now - timedelta(minutes=15),
            end_time=now + timedelta(hours=3),
            estimated_amount=Decimal("180.00"),
            final_amount=Decimal("180.00"),
            currency="BDT",
        )
        db.add(res)
        await db.flush()

        raw_qr = generate_secure_token(24)
        signed_qr = sign_qr_token(raw_qr, org_dhaka.id, res.id)
        qr_ticket = QRTicket(
            organization_id=org_dhaka.id,
            reservation_id=res.id,
            token_hash=hash_token(raw_qr),
            token_prefix=raw_qr[:8],
            status=QRTicketStatus.ACTIVE.value,
            valid_from=res.start_time - timedelta(minutes=15),
            valid_until=res.end_time + timedelta(minutes=30),
        )
        db.add(qr_ticket)

        payment = Payment(
            organization_id=org_dhaka.id,
            reservation_id=res.id,
            idempotency_key="seed-pay-100001",
            gateway=PaymentGateway.SSLCOMMERZ.value,
            transaction_id="PF-TXN-100001",
            gateway_val_id="VAL-SEED-100001",
            amount=Decimal("180.00"),
            currency="BDT",
            status=PaymentStatus.SUCCEEDED.value,
            verified_at=now,
        )
        db.add(payment)

        db.add(
            Notification(
                organization_id=org_dhaka.id,
                user_id=customer.id,
                title="Reservation Confirmed",
                message=f"Booking {res.booking_reference} confirmed. QR token: {signed_qr}",
                category="BOOKING",
            )
        )
        db.add(
            AuditLog(
                organization_id=org_dhaka.id,
                actor_user_id=created_users["owner@dhakametro.bd"].id,
                action="SEED_INITIALIZED",
                resource_type="organization",
                resource_id=str(org_dhaka.id),
                details_json={"locations": 2, "sample_qr": signed_qr},
            )
        )

        await db.commit()
        print("PARKFLOW seed data created successfully.")


if __name__ == "__main__":
    asyncio.run(seed_data())
