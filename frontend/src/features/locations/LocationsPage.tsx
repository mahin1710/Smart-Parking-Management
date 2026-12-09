import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MapContainer, Marker, Popup, TileLayer } from "react-leaflet";
import L from "leaflet";
import { Edit2, History, Layers, MapPin, Plus, Power, Settings2, X } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/app/AuthContext";
import { Button, Card, EmptyState, Input, Select, StatusBadge } from "@/components/ui";
import type {
  HardwareDevice,
  PaginatedSlotsResponse,
  ParkingCategories,
  ParkingFloor,
  ParkingLocation,
  ParkingZone,
  PricingPolicy,
  SlotDetail,
  SlotHistory,
} from "@/types/api";

// Fix Leaflet default marker icons in Vite
delete (L.Icon.Default.prototype as any)._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png",
  iconUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png",
  shadowUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png",
});

const STATUS_STYLES: Record<SlotDetail["effective_status"], { card: string; dot: string; label: string }> = {
  AVAILABLE: {
    card: "border-emerald-300 bg-emerald-50/70 hover:border-emerald-400",
    dot: "bg-emerald-500",
    label: "Available",
  },
  RESERVED: {
    card: "border-amber-300 bg-amber-50/80 hover:border-amber-400",
    dot: "bg-amber-400",
    label: "Reserved",
  },
  HELD: {
    card: "border-blue-300 bg-blue-50/80 hover:border-blue-400",
    dot: "bg-blue-500",
    label: "Temporarily Held",
  },
  OCCUPIED: {
    card: "border-rose-300 bg-rose-50/80 hover:border-rose-400",
    dot: "bg-rose-500",
    label: "Occupied",
  },
  INACTIVE: {
    card: "border-slate-300 bg-slate-100/90 opacity-75 hover:border-slate-400",
    dot: "bg-slate-400",
    label: "Inactive / Unavailable",
  },
};

export function LocationsPage() {
  const qc = useQueryClient();
  const { activeRole } = useAuth();
  const canManageTopology = ["PLATFORM_SUPER_ADMIN", "PARKING_BUSINESS_OWNER", "ORGANIZATION_ADMIN", "LOCATION_MANAGER"].includes(
    activeRole || ""
  );

  const [selectedLocId, setSelectedLocId] = useState<string>("");
  const [panel, setPanel] = useState<"none" | "location" | "floor" | "zone" | "slot" | "hours">("none");

  // Filters, sorting, pagination
  const [floorFilter, setFloorFilter] = useState<string>("");
  const [zoneFilter, setZoneFilter] = useState<string>("");
  const [categoryFilter, setCategoryFilter] = useState<string>("");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [search, setSearch] = useState<string>("");
  const [sortBy, setSortBy] = useState<string>("slot_number");
  const [sortOrder, setSortOrder] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState<number>(1);

  // Forms
  const [locForm, setLocForm] = useState({
    name: "",
    code: "",
    address: "",
    city: "Dhaka",
    latitude: "23.8103",
    longitude: "90.4125",
    total_capacity: "50",
    open_time: "06:00",
    close_time: "23:59",
  });
  const [floorForm, setFloorForm] = useState({ name: "", level_number: "1", sort_order: "1" });
  const [zoneForm, setZoneForm] = useState({ floor_id: "", name: "", code: "", zone_type: "GENERAL" });
  const [slotForm, setSlotForm] = useState({
    floor_id: "",
    zone_id: "",
    slot_number: "",
    slot_type: "STANDARD",
    base_hourly_rate: "60",
    pricing_policy_id: "",
    sensor_device_id: "",
  });
  const [editingSlot, setEditingSlot] = useState<SlotDetail | null>(null);
  const [historySlotId, setHistorySlotId] = useState<string | null>(null);
  const [hoursForm, setHoursForm] = useState({ open_time: "06:00", close_time: "23:59", is_active: true });

  const { data: categories } = useQuery<ParkingCategories>({
    queryKey: ["parking-categories"],
    queryFn: async () => (await api.get("/parking/categories")).data,
  });

  const { data: locations = [], isLoading } = useQuery<ParkingLocation[]>({
    queryKey: ["locations"],
    queryFn: async () => (await api.get("/parking/locations")).data,
  });

  const activeLoc = locations.find((l) => l.id === selectedLocId) || locations[0];

  const { data: floors = [] } = useQuery<ParkingFloor[]>({
    queryKey: ["floors", activeLoc?.id],
    enabled: !!activeLoc?.id,
    queryFn: async () => (await api.get(`/parking/locations/${activeLoc!.id}/floors`)).data,
  });

  const { data: zones = [] } = useQuery<ParkingZone[]>({
    queryKey: ["zones", activeLoc?.id],
    enabled: !!activeLoc?.id,
    queryFn: async () => (await api.get(`/parking/locations/${activeLoc!.id}/zones`)).data,
  });

  const { data: policies = [] } = useQuery<PricingPolicy[]>({
    queryKey: ["pricing-policies"],
    queryFn: async () => (await api.get("/parking/pricing-policies")).data,
  });

  const { data: devices = [] } = useQuery<HardwareDevice[]>({
    queryKey: ["hardware-devices", activeLoc?.id],
    enabled: !!activeLoc?.id && canManageTopology,
    queryFn: async () => (await api.get("/hardware/devices")).data,
  });

  const { data: pagedSlots } = useQuery<PaginatedSlotsResponse>({
    queryKey: [
      "slots-paged",
      activeLoc?.id,
      floorFilter,
      zoneFilter,
      categoryFilter,
      statusFilter,
      search,
      sortBy,
      sortOrder,
      page,
    ],
    enabled: !!activeLoc?.id,
    queryFn: async () => {
      const params: Record<string, string | number> = {
        sort_by: sortBy,
        sort_order: sortOrder,
        page,
        page_size: 24,
      };
      if (floorFilter) params.floor_id = floorFilter;
      if (zoneFilter) params.zone_id = zoneFilter;
      if (categoryFilter) params.slot_type = categoryFilter;
      if (statusFilter) params.status = statusFilter;
      if (search.trim()) params.search = search.trim();
      return (await api.get(`/parking/locations/${activeLoc!.id}/slots/paged`, { params })).data;
    },
  });

  const { data: slotHistory } = useQuery<SlotHistory>({
    queryKey: ["slot-history", historySlotId],
    enabled: !!historySlotId,
    queryFn: async () => (await api.get(`/parking/slots/${historySlotId}/history`)).data,
  });

  const createLocMut = useMutation({
    mutationFn: async () =>
      api.post("/parking/locations", {
        name: locForm.name,
        code: locForm.code,
        address: locForm.address,
        city: locForm.city,
        latitude: Number(locForm.latitude),
        longitude: Number(locForm.longitude),
        total_capacity: Number(locForm.total_capacity),
        operating_hours_json: { open: locForm.open_time, close: locForm.close_time },
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["locations"] });
      setPanel("none");
    },
  });

  const updateLocHoursMut = useMutation({
    mutationFn: async () =>
      api.patch(`/parking/locations/${activeLoc!.id}`, {
        is_active: hoursForm.is_active,
        operating_hours_json: { open: hoursForm.open_time, close: hoursForm.close_time },
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["locations"] });
      setPanel("none");
    },
  });

  const createFloorMut = useMutation({
    mutationFn: async () =>
      api.post("/parking/floors", {
        location_id: activeLoc!.id,
        name: floorForm.name,
        level_number: Number(floorForm.level_number),
        sort_order: Number(floorForm.sort_order),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["floors", activeLoc?.id] });
      setFloorForm({ name: "", level_number: "1", sort_order: "1" });
      setPanel("none");
    },
  });

  const createZoneMut = useMutation({
    mutationFn: async () =>
      api.post("/parking/zones", {
        location_id: activeLoc!.id,
        floor_id: zoneForm.floor_id || floors[0]?.id,
        name: zoneForm.name,
        code: zoneForm.code,
        zone_type: zoneForm.zone_type,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["zones", activeLoc?.id] });
      setZoneForm({ floor_id: "", name: "", code: "", zone_type: "GENERAL" });
      setPanel("none");
    },
  });

  const createSlotMut = useMutation({
    mutationFn: async () =>
      api.post("/parking/slots", {
        location_id: activeLoc!.id,
        floor_id: slotForm.floor_id || floors[0]?.id,
        zone_id: slotForm.zone_id || zones[0]?.id,
        slot_number: slotForm.slot_number,
        slot_type: slotForm.slot_type,
        base_hourly_rate: Number(slotForm.base_hourly_rate),
        pricing_policy_id: slotForm.pricing_policy_id || null,
        sensor_device_id: slotForm.sensor_device_id || null,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["slots-paged", activeLoc?.id] });
      qc.invalidateQueries({ queryKey: ["slots", activeLoc?.id] });
      setSlotForm({ ...slotForm, slot_number: "" });
      setPanel("none");
    },
  });

  const updateSlotMut = useMutation({
    mutationFn: async (payload: { id: string; data: Record<string, any> }) =>
      api.patch(`/parking/slots/${payload.id}`, payload.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["slots-paged", activeLoc?.id] });
      qc.invalidateQueries({ queryKey: ["slots", activeLoc?.id] });
      setEditingSlot(null);
    },
  });

  if (isLoading) return <div className="text-sm text-slate-500">Loading parking facilities...</div>;

  const slots = pagedSlots?.items || [];
  const totalSlots = pagedSlots?.total || 0;
  const totalPages = Math.max(1, Math.ceil(totalSlots / 24));
  const slotCategories = categories?.slot_categories || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Locations & Interactive Slot Grid</h1>
          <p className="text-sm text-slate-500">
            Multi-location inventory, floors, zones, slot categories, operating hours, and live occupancy
          </p>
        </div>
        {canManageTopology && (
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" onClick={() => setPanel(panel === "floor" ? "none" : "floor")} disabled={!activeLoc}>
              <Layers className="h-4 w-4" />
              Add Floor
            </Button>
            <Button variant="outline" onClick={() => setPanel(panel === "zone" ? "none" : "zone")} disabled={!activeLoc || floors.length === 0}>
              <MapPin className="h-4 w-4" />
              Add Zone
            </Button>
            <Button variant="outline" onClick={() => setPanel(panel === "slot" ? "none" : "slot")} disabled={!activeLoc || zones.length === 0}>
              <Plus className="h-4 w-4" />
              Add Slot
            </Button>
            <Button onClick={() => setPanel(panel === "location" ? "none" : "location")}>
              <Plus className="h-4 w-4" />
              Add Location
            </Button>
          </div>
        )}
      </div>

      {panel === "location" && (
        <Card className="p-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-900">New Parking Location</h3>
          <div className="grid gap-3 sm:grid-cols-3">
            <Input placeholder="Location Name" value={locForm.name} onChange={(e) => setLocForm({ ...locForm, name: e.target.value })} />
            <Input placeholder="Code (e.g. DHK-UTT-03)" value={locForm.code} onChange={(e) => setLocForm({ ...locForm, code: e.target.value })} />
            <Input placeholder="Address" value={locForm.address} onChange={(e) => setLocForm({ ...locForm, address: e.target.value })} />
            <Input placeholder="Latitude" value={locForm.latitude} onChange={(e) => setLocForm({ ...locForm, latitude: e.target.value })} />
            <Input placeholder="Longitude" value={locForm.longitude} onChange={(e) => setLocForm({ ...locForm, longitude: e.target.value })} />
            <Input placeholder="Capacity" type="number" value={locForm.total_capacity} onChange={(e) => setLocForm({ ...locForm, total_capacity: e.target.value })} />
            <Input placeholder="Opens (e.g. 06:00)" value={locForm.open_time} onChange={(e) => setLocForm({ ...locForm, open_time: e.target.value })} />
            <Input placeholder="Closes (e.g. 23:59)" value={locForm.close_time} onChange={(e) => setLocForm({ ...locForm, close_time: e.target.value })} />
          </div>
          <div className="mt-3 flex justify-end gap-2">
            <Button variant="outline" onClick={() => setPanel("none")}>Cancel</Button>
            <Button onClick={() => createLocMut.mutate()} disabled={createLocMut.isPending}>Save Location</Button>
          </div>
        </Card>
      )}

      {panel === "floor" && activeLoc && (
        <Card className="p-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-900">Add Floor to {activeLoc.name}</h3>
          <div className="grid gap-3 sm:grid-cols-3">
            <Input placeholder="Floor Name (e.g. Level 2)" value={floorForm.name} onChange={(e) => setFloorForm({ ...floorForm, name: e.target.value })} />
            <Input placeholder="Level Number" type="number" value={floorForm.level_number} onChange={(e) => setFloorForm({ ...floorForm, level_number: e.target.value })} />
            <Input placeholder="Sort Order" type="number" value={floorForm.sort_order} onChange={(e) => setFloorForm({ ...floorForm, sort_order: e.target.value })} />
          </div>
          <div className="mt-3 flex justify-end gap-2">
            <Button variant="outline" onClick={() => setPanel("none")}>Cancel</Button>
            <Button onClick={() => createFloorMut.mutate()} disabled={createFloorMut.isPending}>Save Floor</Button>
          </div>
        </Card>
      )}

      {panel === "zone" && activeLoc && (
        <Card className="p-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-900">Add Zone to {activeLoc.name}</h3>
          <div className="grid gap-3 sm:grid-cols-4">
            <Select value={zoneForm.floor_id || floors[0]?.id || ""} onChange={(e) => setZoneForm({ ...zoneForm, floor_id: e.target.value })}>
              {floors.map((f) => (
                <option key={f.id} value={f.id}>{f.name}</option>
              ))}
            </Select>
            <Input placeholder="Zone Name (e.g. Zone C)" value={zoneForm.name} onChange={(e) => setZoneForm({ ...zoneForm, name: e.target.value })} />
            <Input placeholder="Zone Code (e.g. ZC)" value={zoneForm.code} onChange={(e) => setZoneForm({ ...zoneForm, code: e.target.value })} />
            <Input placeholder="Zone Type (GENERAL / EV)" value={zoneForm.zone_type} onChange={(e) => setZoneForm({ ...zoneForm, zone_type: e.target.value })} />
          </div>
          <div className="mt-3 flex justify-end gap-2">
            <Button variant="outline" onClick={() => setPanel("none")}>Cancel</Button>
            <Button onClick={() => createZoneMut.mutate()} disabled={createZoneMut.isPending}>Save Zone</Button>
          </div>
        </Card>
      )}

      {panel === "slot" && activeLoc && (
        <Card className="p-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-900">Add Parking Slot to {activeLoc.name}</h3>
          <div className="grid gap-3 sm:grid-cols-3">
            <Select value={slotForm.floor_id || floors[0]?.id || ""} onChange={(e) => setSlotForm({ ...slotForm, floor_id: e.target.value })}>
              {floors.map((f) => (
                <option key={f.id} value={f.id}>{f.name}</option>
              ))}
            </Select>
            <Select value={slotForm.zone_id || zones[0]?.id || ""} onChange={(e) => setSlotForm({ ...slotForm, zone_id: e.target.value })}>
              {zones.map((z) => (
                <option key={z.id} value={z.id}>{z.name}</option>
              ))}
            </Select>
            <Input placeholder="Slot Number (e.g. B2-05)" value={slotForm.slot_number} onChange={(e) => setSlotForm({ ...slotForm, slot_number: e.target.value })} />
            <Select value={slotForm.slot_type} onChange={(e) => setSlotForm({ ...slotForm, slot_type: e.target.value })}>
              {slotCategories.map((c) => (
                <option key={c.code} value={c.code}>{c.label}</option>
              ))}
            </Select>
            <Input placeholder="Hourly Rate (BDT)" type="number" value={slotForm.base_hourly_rate} onChange={(e) => setSlotForm({ ...slotForm, base_hourly_rate: e.target.value })} />
            <Select value={slotForm.pricing_policy_id} onChange={(e) => setSlotForm({ ...slotForm, pricing_policy_id: e.target.value })}>
              <option value="">Default Pricing Policy</option>
              {policies.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </Select>
          </div>
          <div className="mt-3 flex justify-end gap-2">
            <Button variant="outline" onClick={() => setPanel("none")}>Cancel</Button>
            <Button onClick={() => createSlotMut.mutate()} disabled={createSlotMut.isPending}>Save Slot</Button>
          </div>
        </Card>
      )}

      {panel === "hours" && activeLoc && (
        <Card className="p-5">
          <h3 className="mb-3 text-sm font-semibold text-slate-900">Operating Hours & Availability — {activeLoc.name}</h3>
          <div className="grid gap-3 sm:grid-cols-3">
            <Input placeholder="Open Time (06:00)" value={hoursForm.open_time} onChange={(e) => setHoursForm({ ...hoursForm, open_time: e.target.value })} />
            <Input placeholder="Close Time (23:59)" value={hoursForm.close_time} onChange={(e) => setHoursForm({ ...hoursForm, close_time: e.target.value })} />
            <Select value={hoursForm.is_active ? "true" : "false"} onChange={(e) => setHoursForm({ ...hoursForm, is_active: e.target.value === "true" })}>
              <option value="true">Location Active (Accepting Bookings)</option>
              <option value="false">Location Disabled (Unavailable)</option>
            </Select>
          </div>
          <div className="mt-3 flex justify-end gap-2">
            <Button variant="outline" onClick={() => setPanel("none")}>Cancel</Button>
            <Button onClick={() => updateLocHoursMut.mutate()} disabled={updateLocHoursMut.isPending}>Update Availability</Button>
          </div>
        </Card>
      )}

      {locations.length === 0 ? (
        <EmptyState title="No parking locations" description="Create your first parking location to configure floors, zones, and slots." />
      ) : (
        <>
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2 overflow-hidden">
              <div className="h-72 w-full">
                <MapContainer center={[activeLoc.latitude, activeLoc.longitude]} zoom={13} style={{ height: "100%", width: "100%" }}>
                  <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
                  {locations.map((loc) => (
                    <Marker key={loc.id} position={[loc.latitude, loc.longitude]}>
                      <Popup>
                        <div className="text-xs">
                          <div className="font-bold">{loc.name}</div>
                          <div>{loc.address}</div>
                          <div className="mt-1 font-medium text-blue-600">Capacity: {loc.total_capacity}</div>
                        </div>
                      </Popup>
                    </Marker>
                  ))}
                </MapContainer>
              </div>
            </Card>

            <Card className="space-y-2 p-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-slate-900">Facilities ({locations.length})</h3>
                {canManageTopology && activeLoc && (
                  <button
                    onClick={() => {
                      setHoursForm({
                        open_time: String(activeLoc.operating_hours_json?.open || "06:00"),
                        close_time: String(activeLoc.operating_hours_json?.close || "23:59"),
                        is_active: activeLoc.is_active,
                      });
                      setPanel(panel === "hours" ? "none" : "hours");
                    }}
                    className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:underline"
                  >
                    <Settings2 className="h-3.5 w-3.5" />
                    Hours & Status
                  </button>
                )}
              </div>
              <div className="space-y-2">
                {locations.map((loc) => (
                  <button
                    key={loc.id}
                    onClick={() => {
                      setSelectedLocId(loc.id);
                      setPage(1);
                      setFloorFilter("");
                      setZoneFilter("");
                    }}
                    className={`w-full rounded-lg border p-3 text-left transition ${
                      activeLoc?.id === loc.id ? "border-blue-500 bg-blue-50/50" : "border-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-semibold text-slate-900">{loc.name}</span>
                      <span className="font-mono text-[11px] text-slate-500">{loc.code}</span>
                    </div>
                    <p className="mt-0.5 text-xs text-slate-500">{loc.address}</p>
                    <div className="mt-2 flex items-center justify-between text-[11px] text-slate-600">
                      <span>{loc.is_active ? "Active" : "Inactive"} • Cap {loc.total_capacity}</span>
                      <span>
                        {String(loc.operating_hours_json?.open || "00:00")}–{String(loc.operating_hours_json?.close || "23:59")}
                      </span>
                    </div>
                  </button>
                ))}
              </div>
            </Card>
          </div>

          <Card className="p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <h2 className="text-base font-semibold text-slate-900">Interactive Slot Layout — {activeLoc?.name}</h2>
                <p className="text-xs text-slate-500">
                  Showing {slots.length} of {totalSlots} slots ({floors.length} floors, {zones.length} zones)
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-3 text-xs">
                {Object.entries(STATUS_STYLES).map(([key, meta]) => (
                  <span key={key} className="inline-flex items-center gap-1.5 text-slate-600">
                    <span className={`h-2.5 w-2.5 rounded-full ${meta.dot}`} />
                    {meta.label}
                  </span>
                ))}
              </div>
            </div>

            <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-6">
              <Input
                placeholder="Search slot #..."
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
              />
              <Select
                value={floorFilter}
                onChange={(e) => {
                  setFloorFilter(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">All Floors</option>
                {floors.map((f) => (
                  <option key={f.id} value={f.id}>{f.name}</option>
                ))}
              </Select>
              <Select
                value={zoneFilter}
                onChange={(e) => {
                  setZoneFilter(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">All Zones</option>
                {zones.map((z) => (
                  <option key={z.id} value={z.id}>{z.name}</option>
                ))}
              </Select>
              <Select
                value={categoryFilter}
                onChange={(e) => {
                  setCategoryFilter(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">All Categories</option>
                {slotCategories.map((c) => (
                  <option key={c.code} value={c.code}>{c.label}</option>
                ))}
              </Select>
              <Select
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">All Statuses</option>
                <option value="AVAILABLE">Available (Green)</option>
                <option value="RESERVED">Reserved (Yellow)</option>
                <option value="HELD">Temporarily Held (Blue)</option>
                <option value="OCCUPIED">Occupied (Red)</option>
                <option value="INACTIVE">Inactive (Gray)</option>
              </Select>
              <Select
                value={`${sortBy}:${sortOrder}`}
                onChange={(e) => {
                  const [sb, so] = e.target.value.split(":");
                  setSortBy(sb);
                  setSortOrder(so as "asc" | "desc");
                }}
              >
                <option value="slot_number:asc">Sort: Slot # (A-Z)</option>
                <option value="slot_number:desc">Sort: Slot # (Z-A)</option>
                <option value="base_hourly_rate:asc">Sort: Rate (Low-High)</option>
                <option value="base_hourly_rate:desc">Sort: Rate (High-Low)</option>
                <option value="slot_type:asc">Sort: Category</option>
              </Select>
            </div>

            {slots.length === 0 ? (
              <EmptyState title="No matching slots" description="Adjust your filters or add a new parking slot." />
            ) : (
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6">
                {slots.map((slot) => {
                  const style = STATUS_STYLES[slot.effective_status] || STATUS_STYLES.AVAILABLE;
                  return (
                    <div key={slot.id} className={`rounded-lg border p-3 transition ${style.card}`}>
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-sm font-bold text-slate-900">{slot.slot_number}</span>
                        <span className={`h-2.5 w-2.5 rounded-full ${style.dot}`} title={style.label} />
                      </div>
                      <div className="mt-1 text-[11px] font-medium text-slate-600">
                        {slot.slot_type.replace(/_/g, " ")}
                      </div>
                      <div className="text-[10px] text-slate-500">
                        {slot.floor_name || "Floor"} • {slot.zone_name || "Zone"}
                      </div>
                      <div className="mt-1.5 text-xs font-semibold text-slate-800">
                        BDT {slot.base_hourly_rate}/hr
                      </div>
                      <div className="mt-2 flex items-center justify-between gap-1">
                        <StatusBadge status={slot.effective_status} />
                        <div className="flex gap-1">
                          <button
                            onClick={() => setHistorySlotId(slot.id)}
                            className="rounded p-1 text-slate-500 hover:bg-white/80 hover:text-slate-800"
                            title="Slot History"
                          >
                            <History className="h-3.5 w-3.5" />
                          </button>
                          {canManageTopology && (
                            <>
                              <button
                                onClick={() => setEditingSlot(slot)}
                                className="rounded p-1 text-slate-500 hover:bg-white/80 hover:text-blue-700"
                                title="Edit Slot"
                              >
                                <Edit2 className="h-3.5 w-3.5" />
                              </button>
                              <button
                                onClick={() =>
                                  updateSlotMut.mutate({
                                    id: slot.id,
                                    data: { is_active: !slot.is_active },
                                  })
                                }
                                className="rounded p-1 text-slate-500 hover:bg-white/80 hover:text-rose-700"
                                title={slot.is_active ? "Disable Slot" : "Enable Slot"}
                              >
                                <Power className="h-3.5 w-3.5" />
                              </button>
                            </>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            <div className="flex items-center justify-between border-t border-slate-200 pt-3 text-xs text-slate-600">
              <span>
                Page {page} of {totalPages} ({totalSlots} total slots)
              </span>
              <div className="flex gap-2">
                <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                  Previous
                </Button>
                <Button variant="outline" size="sm" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>
                  Next
                </Button>
              </div>
            </div>
          </Card>

          {editingSlot && (
            <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
              <Card className="w-full max-w-md p-5 space-y-4">
                <div className="flex items-center justify-between">
                  <h3 className="text-base font-semibold text-slate-900">Edit Slot {editingSlot.slot_number}</h3>
                  <button onClick={() => setEditingSlot(null)} className="text-slate-400 hover:text-slate-700">
                    <X className="h-4 w-4" />
                  </button>
                </div>
                <div className="space-y-3">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">Category</label>
                    <Select
                      value={editingSlot.slot_type}
                      onChange={(e) => setEditingSlot({ ...editingSlot, slot_type: e.target.value })}
                    >
                      {slotCategories.map((c) => (
                        <option key={c.code} value={c.code}>{c.label}</option>
                      ))}
                    </Select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">Base Hourly Rate (BDT)</label>
                    <Input
                      type="number"
                      value={editingSlot.base_hourly_rate}
                      onChange={(e) => setEditingSlot({ ...editingSlot, base_hourly_rate: e.target.value })}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">Pricing Policy</label>
                    <Select
                      value={editingSlot.pricing_policy_id || ""}
                      onChange={(e) => setEditingSlot({ ...editingSlot, pricing_policy_id: e.target.value || null })}
                    >
                      <option value="">Default Policy</option>
                      {policies.map((p) => (
                        <option key={p.id} value={p.id}>{p.name}</option>
                      ))}
                    </Select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">Sensor Device</label>
                    <Select
                      value={editingSlot.sensor_device_id || ""}
                      onChange={(e) => setEditingSlot({ ...editingSlot, sensor_device_id: e.target.value || null })}
                    >
                      <option value="">No Sensor Linked</option>
                      {devices.map((d) => (
                        <option key={d.id} value={d.id}>{d.name} ({d.device_code})</option>
                      ))}
                    </Select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-700">Occupancy / Maintenance</label>
                    <Select
                      value={editingSlot.occupancy_status}
                      onChange={(e) =>
                        setEditingSlot({
                          ...editingSlot,
                          occupancy_status: e.target.value as SlotDetail["occupancy_status"],
                        })
                      }
                    >
                      <option value="VACANT">VACANT</option>
                      <option value="OCCUPIED">OCCUPIED</option>
                      <option value="MAINTENANCE">MAINTENANCE</option>
                    </Select>
                  </div>
                </div>
                <div className="flex justify-end gap-2">
                  <Button variant="outline" onClick={() => setEditingSlot(null)}>Cancel</Button>
                  <Button
                    onClick={() =>
                      updateSlotMut.mutate({
                        id: editingSlot.id,
                        data: {
                          slot_type: editingSlot.slot_type,
                          base_hourly_rate: Number(editingSlot.base_hourly_rate),
                          pricing_policy_id: editingSlot.pricing_policy_id,
                          sensor_device_id: editingSlot.sensor_device_id,
                          occupancy_status: editingSlot.occupancy_status,
                        },
                      })
                    }
                    disabled={updateSlotMut.isPending}
                  >
                    Save Changes
                  </Button>
                </div>
              </Card>
            </div>
          )}

          {historySlotId && (
            <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
              <Card className="w-full max-w-lg p-5 space-y-4 max-h-[80vh] overflow-y-auto">
                <div className="flex items-center justify-between">
                  <h3 className="text-base font-semibold text-slate-900">
                    Slot History — {slotHistory?.slot_number || "..."}
                  </h3>
                  <button onClick={() => setHistorySlotId(null)} className="text-slate-400 hover:text-slate-700">
                    <X className="h-4 w-4" />
                  </button>
                </div>
                <div>
                  <h4 className="mb-2 text-xs font-semibold uppercase text-slate-500">Recent Reservations</h4>
                  {slotHistory?.reservations.length ? (
                    <div className="space-y-2">
                      {slotHistory.reservations.map((r) => (
                        <div key={r.id} className="flex items-center justify-between rounded-lg border border-slate-200 p-2.5 text-xs">
                          <div>
                            <div className="font-mono font-semibold text-slate-900">{r.booking_reference}</div>
                            <div className="text-slate-500">{new Date(r.start_time).toLocaleString()}</div>
                          </div>
                          <StatusBadge status={r.status} />
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-slate-500">No reservations recorded for this slot.</p>
                  )}
                </div>
                <div>
                  <h4 className="mb-2 text-xs font-semibold uppercase text-slate-500">Gate Events</h4>
                  {slotHistory?.gate_events.length ? (
                    <div className="space-y-2">
                      {slotHistory.gate_events.map((g) => (
                        <div key={g.id} className="flex items-center justify-between rounded-lg border border-slate-200 p-2.5 text-xs">
                          <div>
                            <div className="font-medium text-slate-900">{g.action}</div>
                            <div className="text-slate-500">{g.license_plate || g.reason || "—"}</div>
                          </div>
                          <span className="text-slate-400">{new Date(g.created_at).toLocaleString()}</span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-slate-500">No gate events recorded for this slot.</p>
                  )}
                </div>
              </Card>
            </div>
          )}
        </>
      )}
    </div>
  );
}
