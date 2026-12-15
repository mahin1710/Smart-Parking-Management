export interface MembershipSummary {
  organization_id: string;
  organization_name: string;
  organization_slug: string;
  role: string;
  assigned_location_ids: string[];
}

export interface UserSummary {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  is_super_admin: boolean;
  is_active: boolean;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: UserSummary;
  active_organization_id: string | null;
  active_role: string | null;
  memberships: MembershipSummary[];
}

export interface ParkingLocation {
  id: string;
  organization_id: string;
  name: string;
  code: string;
  address: string;
  city: string;
  country: string;
  latitude: number;
  longitude: number;
  total_capacity: number;
  is_active: boolean;
  operating_hours_json?: Record<string, string>;
}

export interface ParkingFloor {
  id: string;
  location_id: string;
  name: string;
  level_number: number;
  sort_order: number;
  is_active: boolean;
}

export interface ParkingZone {
  id: string;
  location_id: string;
  floor_id: string;
  name: string;
  code: string;
  zone_type: string;
  is_active: boolean;
}

export interface ParkingSlot {
  id: string;
  location_id: string;
  floor_id: string;
  zone_id: string;
  slot_number: string;
  slot_type: string;
  base_hourly_rate: string;
  occupancy_status: "VACANT" | "OCCUPIED" | "MAINTENANCE";
  is_active: boolean;
}

export interface Reservation {
  id: string;
  location_id: string;
  slot_id: string;
  booking_reference: string;
  booking_type: string;
  status: string;
  start_time: string;
  end_time: string;
  hold_expires_at: string | null;
  actual_entry_at: string | null;
  actual_exit_at: string | null;
  estimated_amount: string;
  final_amount: string;
  overstay_amount: string;
  currency: string;
  created_at: string;
}

export interface Payment {
  id: string;
  reservation_id: string;
  idempotency_key: string;
  gateway: string;
  transaction_id: string;
  amount: string;
  currency: string;
  status: string;
  verified_at: string | null;
  created_at: string;
}

export interface Refund {
  id: string;
  payment_id: string;
  reservation_id: string;
  amount: string;
  reason: string;
  status: string;
  gateway_refund_ref: string | null;
  created_at: string;
}

export interface HardwareDevice {
  id: string;
  location_id: string;
  name: string;
  device_code: string;
  device_type: string;
  status: "ONLINE" | "OFFLINE" | "ERROR";
  last_seen_at: string | null;
  firmware_version: string | null;
}

export interface DashboardStats {
  total_locations: number;
  total_slots: number;
  available_slots: number;
  reserved_slots: number;
  occupied_slots: number;
  held_slots: number;
  vacant_slots: number;
  occupancy_rate_pct: number;
  active_reservations: number;
  currently_parked_vehicles: number;
  todays_reservations: number;
  todays_revenue: string;
  total_revenue: string;
  recent_entries_count: number;
  recent_exits_count: number;
  currency: string;
  online_devices: number;
}

export interface GateAccessLog {
  id: string;
  location_id: string;
  reservation_id: string | null;
  action: string;
  reason: string | null;
  license_plate: string | null;
  created_at: string;
}

export interface SlotDetail extends ParkingSlot {
  pricing_policy_id: string | null;
  sensor_device_id?: string | null;
  reservation_status: string | null;
  effective_status: "AVAILABLE" | "RESERVED" | "HELD" | "OCCUPIED" | "INACTIVE";
  floor_name: string | null;
  zone_name: string | null;
  pricing_policy_name: string | null;
}

export interface PaginatedSlotsResponse {
  items: SlotDetail[];
  total: number;
  page: number;
  page_size: number;
}

export interface CategoryItem {
  code: string;
  label: string;
}

export interface ParkingCategories {
  slot_categories: CategoryItem[];
  vehicle_categories: CategoryItem[];
}

export interface PricingPolicy {
  id: string;
  organization_id: string;
  location_id: string | null;
  name: string;
  slot_type: string;
  base_hourly_rate: string;
  peak_multiplier: string;
  peak_start_hour: number;
  peak_end_hour: number;
  weekend_multiplier: string;
  daily_max_cap: string | null;
  overstay_hourly_rate: string;
  grace_minutes: number;
  is_active: boolean;
}

export interface SlotHistory {
  slot_id: string;
  slot_number: string;
  reservations: {
    id: string;
    booking_reference: string;
    status: string;
    booking_type: string;
    start_time: string;
    end_time: string;
    actual_entry_at: string | null;
    actual_exit_at: string | null;
  }[];
  gate_events: {
    id: string;
    action: string;
    reason: string | null;
    license_plate: string | null;
    created_at: string;
  }[];
}
