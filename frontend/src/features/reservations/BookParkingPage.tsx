import React, { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MapContainer, Marker, Popup, TileLayer } from "react-leaflet";
import L from "leaflet";
import { QRCodeSVG } from "qrcode.react";
import { Car, CheckCircle2, Clock, CreditCard, MapPin, Search } from "lucide-react";
import { api } from "@/lib/api";
import { Button, Card, EmptyState, Input, Select, StatusBadge } from "@/components/ui";
import type {
  ParkingCategories,
  ParkingFloor,
  ParkingLocation,
  ParkingSlot,
  ParkingZone,
  Reservation,
} from "@/types/api";

delete (L.Icon.Default.prototype as any)._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png",
  iconUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png",
  shadowUrl: "https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png",
});

function toLocalDateTimeInput(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

interface Vehicle {
  id: string;
  license_plate: string;
  vehicle_type: string;
  make_model: string | null;
}

export function BookParkingPage() {
  const qc = useQueryClient();

  // Step 1-2: Location search & selection
  const [locSearch, setLocSearch] = useState("");
  const [locationId, setLocationId] = useState("");

  // Step 5-7: Entry/Exit local datetime & filters
  const [entryLocal, setEntryLocal] = useState(() => toLocalDateTimeInput(new Date(Date.now() + 15 * 60_000)));
  const [exitLocal, setExitLocal] = useState(() => toLocalDateTimeInput(new Date(Date.now() + 135 * 60_000)));
  const [slotType, setSlotType] = useState("");
  const [floorId, setFloorId] = useState("");
  const [zoneId, setZoneId] = useState("");

  // Step 9-10: Slot & Vehicle selection
  const [selectedSlot, setSelectedSlot] = useState<ParkingSlot | null>(null);
  const [selectedVehicleId, setSelectedVehicleId] = useState("");
  const [newPlate, setNewPlate] = useState("");
  const [newMakeModel, setNewMakeModel] = useState("");

  // Step 11-13: Hold, Payment & Confirmation
  const [holdIdemKey, setHoldIdemKey] = useState(() => `hold-${crypto.randomUUID()}`);
  const [payIdemKey, setPayIdemKey] = useState(() => `pay-${crypto.randomUUID()}`);
  const [heldReservation, setHeldReservation] = useState<Reservation | null>(null);
  const [paymentData, setPaymentData] = useState<any>(null);
  const [confirmedQr, setConfirmedQr] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const { data: categories } = useQuery<ParkingCategories>({
    queryKey: ["parking-categories"],
    queryFn: async () => (await api.get("/parking/categories")).data,
  });

  const { data: locations = [] } = useQuery<ParkingLocation[]>({
    queryKey: ["locations"],
    queryFn: async () => (await api.get("/parking/locations")).data,
  });

  const filteredLocations = useMemo(() => {
    const q = locSearch.trim().toLowerCase();
    if (!q) return locations.filter((l) => l.is_active);
    return locations.filter(
      (l) =>
        l.is_active &&
        (l.name.toLowerCase().includes(q) || l.address.toLowerCase().includes(q) || l.city.toLowerCase().includes(q))
    );
  }, [locations, locSearch]);

  const activeLoc = filteredLocations.find((l) => l.id === locationId) || filteredLocations[0];
  const activeLocId = activeLoc?.id || "";

  const startIso = useMemo(() => new Date(entryLocal).toISOString(), [entryLocal]);
  const endIso = useMemo(() => new Date(exitLocal).toISOString(), [exitLocal]);
  const validWindow = new Date(exitLocal).getTime() > new Date(entryLocal).getTime();

  const { data: floors = [] } = useQuery<ParkingFloor[]>({
    queryKey: ["floors", activeLocId],
    enabled: !!activeLocId,
    queryFn: async () => (await api.get(`/parking/locations/${activeLocId}/floors`)).data,
  });

  const { data: zones = [] } = useQuery<ParkingZone[]>({
    queryKey: ["zones", activeLocId],
    enabled: !!activeLocId,
    queryFn: async () => (await api.get(`/parking/locations/${activeLocId}/zones`)).data,
  });

  const { data: vehicles = [] } = useQuery<Vehicle[]>({
    queryKey: ["vehicles"],
    queryFn: async () => (await api.get("/parking/vehicles")).data,
  });

  const { data: availableSlots = [], isFetching } = useQuery<ParkingSlot[]>({
    queryKey: ["availability", activeLocId, slotType, floorId, zoneId, startIso, endIso],
    enabled: !!activeLocId && validWindow,
    queryFn: async () =>
      (
        await api.get(`/parking/locations/${activeLocId}/availability`, {
          params: {
            start_time: startIso,
            end_time: endIso,
            slot_type: slotType || undefined,
            floor_id: floorId || undefined,
            zone_id: zoneId || undefined,
          },
        })
      ).data,
  });

  const { data: quote } = useQuery({
    queryKey: ["quote", activeLocId, selectedSlot?.id, startIso, endIso],
    enabled: !!activeLocId && !!selectedSlot && validWindow,
    queryFn: async () =>
      (
        await api.post("/parking/quote", {
          location_id: activeLocId,
          slot_id: selectedSlot!.id,
          start_time: startIso,
          end_time: endIso,
        })
      ).data,
  });

  const registerVehicleMut = useMutation({
    mutationFn: async () =>
      (
        await api.post("/parking/vehicles", {
          license_plate: newPlate.trim().toUpperCase(),
          vehicle_type: slotType || "STANDARD",
          make_model: newMakeModel.trim() || undefined,
        })
      ).data,
    onSuccess: (v: Vehicle) => {
      qc.invalidateQueries({ queryKey: ["vehicles"] });
      setSelectedVehicleId(v.id);
      setNewPlate("");
      setNewMakeModel("");
      setError(null);
    },
    onError: (err: any) => setError(err.response?.data?.detail?.message || "Failed to register vehicle"),
  });

  const holdMutation = useMutation({
    mutationFn: async () =>
      (
        await api.post("/reservations/hold", {
          location_id: activeLocId,
          slot_id: selectedSlot!.id,
          vehicle_id: selectedVehicleId || vehicles[0]?.id || null,
          start_time: startIso,
          end_time: endIso,
          idempotency_key: holdIdemKey,
        })
      ).data,
    onSuccess: (res: Reservation) => {
      setError(null);
      setHeldReservation(res);
      setPayIdemKey(`pay-${res.id}-${crypto.randomUUID()}`);
      qc.invalidateQueries({ queryKey: ["availability"] });
      qc.invalidateQueries({ queryKey: ["reservations"] });
    },
    onError: (err: any) => {
      setHoldIdemKey(`hold-${crypto.randomUUID()}`);
      setError(err.response?.data?.detail?.message || "Failed to hold slot — it may have just been booked.");
    },
  });

  const initiatePayMutation = useMutation({
    mutationFn: async () =>
      (
        await api.post("/payments/initiate", {
          reservation_id: heldReservation!.id,
          idempotency_key: payIdemKey,
          gateway: "SSLCOMMERZ",
        })
      ).data,
    onSuccess: (data) => {
      setError(null);
      setPaymentData(data);
    },
    onError: (err: any) => setError(err.response?.data?.detail?.message || "Payment initiation failed"),
  });

  const verifySandboxMutation = useMutation({
    mutationFn: async () =>
      (
        await api.post("/payments/sslcommerz/verify", {
          transaction_id: paymentData.transaction_id,
          val_id: `SANDBOX-VAL-${Date.now()}`,
        })
      ).data,
    onSuccess: (data) => {
      setConfirmedQr(data.qr_payload);
      qc.invalidateQueries({ queryKey: ["reservations"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const cancelHoldMutation = useMutation({
    mutationFn: async () => (await api.post(`/reservations/${heldReservation!.id}/cancel`)).data,
    onSuccess: () => {
      setHeldReservation(null);
      setPaymentData(null);
      setSelectedSlot(null);
      setHoldIdemKey(`hold-${crypto.randomUUID()}`);
      qc.invalidateQueries({ queryKey: ["availability"] });
      qc.invalidateQueries({ queryKey: ["reservations"] });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Find & Book Parking</h1>
        <p className="text-sm text-slate-500">
          Discover locations on the map, check real-time availability, register your vehicle, and receive an instant QR ticket
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>
      )}

      {confirmedQr ? (
        <Card className="mx-auto max-w-md p-8 text-center">
          <CheckCircle2 className="mx-auto h-12 w-12 text-emerald-600" />
          <h2 className="mt-3 text-lg font-bold text-slate-900">Booking Confirmed!</h2>
          <p className="mt-1 text-xs text-slate-500">
            Reference: <span className="font-mono font-semibold">{heldReservation?.booking_reference}</span>
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {activeLoc?.name} • Slot {selectedSlot?.slot_number}
          </p>
          <div className="my-6 flex justify-center rounded-xl border border-slate-200 bg-white p-4">
            <QRCodeSVG value={confirmedQr} size={180} />
          </div>
          <p className="break-all rounded-lg bg-slate-100 p-2 font-mono text-[11px] text-slate-700">{confirmedQr}</p>
          <Button
            className="mt-5 w-full"
            onClick={() => {
              setConfirmedQr(null);
              setHeldReservation(null);
              setPaymentData(null);
              setSelectedSlot(null);
              setHoldIdemKey(`hold-${crypto.randomUUID()}`);
            }}
          >
            Book Another Slot
          </Button>
        </Card>
      ) : heldReservation ? (
        <Card className="mx-auto max-w-lg p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-slate-900">Booking Summary & Checkout</h2>
            <StatusBadge status={heldReservation.status} />
          </div>
          <div className="space-y-1.5 rounded-lg bg-slate-50 p-4 text-sm">
            <div className="flex justify-between">
              <span className="text-slate-500">Booking Reference</span>
              <span className="font-mono font-semibold">{heldReservation.booking_reference}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Facility & Slot</span>
              <span className="font-medium text-slate-900">
                {activeLoc?.name} ({selectedSlot?.slot_number})
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Window (Local Time)</span>
              <span className="text-xs text-slate-700">
                {new Date(heldReservation.start_time).toLocaleString()} →{" "}
                {new Date(heldReservation.end_time).toLocaleTimeString()}
              </span>
            </div>
            <div className="flex justify-between pt-1">
              <span className="text-slate-500">Total Amount</span>
              <span className="font-bold text-slate-900">
                {heldReservation.currency} {heldReservation.estimated_amount}
              </span>
            </div>
            <div className="flex items-center gap-1.5 pt-2 text-xs text-amber-700">
              <Clock className="h-3.5 w-3.5" />
              Hold expires at {heldReservation.hold_expires_at ? new Date(heldReservation.hold_expires_at).toLocaleTimeString() : "soon"}
            </div>
          </div>

          {!paymentData ? (
            <div className="flex gap-2">
              <Button variant="outline" className="w-1/3" onClick={() => cancelHoldMutation.mutate()} disabled={cancelHoldMutation.isPending}>
                Cancel Hold
              </Button>
              <Button className="w-2/3" onClick={() => initiatePayMutation.mutate()} disabled={initiatePayMutation.isPending}>
                <CreditCard className="h-4 w-4" />
                {initiatePayMutation.isPending ? "Initiating SSLCommerz..." : "Proceed to Payment"}
              </Button>
            </div>
          ) : (
            <div className="space-y-3 rounded-lg border border-blue-200 bg-blue-50/50 p-4">
              <div className="text-xs font-semibold text-blue-900">
                SSLCommerz Gateway Session Ready ({paymentData.transaction_id})
              </div>
              <p className="text-xs text-blue-700">
                Confirm payment via server-side verification to issue your single-use QR entry ticket.
              </p>
              <Button className="w-full" onClick={() => verifySandboxMutation.mutate()} disabled={verifySandboxMutation.isPending}>
                {verifySandboxMutation.isPending ? "Verifying with SSLCommerz..." : "Complete Sandbox Payment & Issue QR"}
              </Button>
            </div>
          )}
        </Card>
      ) : (
        <>
          {/* Discovery: Search + Map + Facility Details */}
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="p-4 space-y-3">
              <div className="relative">
                <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <Input
                  className="pl-9"
                  placeholder="Search city, area, or garage..."
                  value={locSearch}
                  onChange={(e) => setLocSearch(e.target.value)}
                />
              </div>
              <div className="max-h-60 space-y-2 overflow-y-auto">
                {filteredLocations.map((loc) => (
                  <button
                    key={loc.id}
                    onClick={() => {
                      setLocationId(loc.id);
                      setFloorId("");
                      setZoneId("");
                      setSelectedSlot(null);
                    }}
                    className={`w-full rounded-lg border p-3 text-left transition ${
                      activeLoc?.id === loc.id ? "border-blue-500 bg-blue-50/50" : "border-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-semibold text-slate-900">{loc.name}</span>
                      <MapPin className="h-3.5 w-3.5 text-blue-600" />
                    </div>
                    <p className="mt-0.5 text-xs text-slate-500">{loc.address}, {loc.city}</p>
                    <p className="mt-1 text-[11px] text-slate-600">
                      Capacity: {loc.total_capacity} • Hours: {loc.operating_hours_json?.open || "00:00"}–{loc.operating_hours_json?.close || "23:59"}
                    </p>
                  </button>
                ))}
                {filteredLocations.length === 0 && (
                  <p className="text-xs text-slate-500">No active parking facilities match your search.</p>
                )}
              </div>
            </Card>

            <Card className="overflow-hidden lg:col-span-2">
              {activeLoc ? (
                <div className="h-72 w-full">
                  <MapContainer center={[activeLoc.latitude, activeLoc.longitude]} zoom={13} style={{ height: "100%", width: "100%" }}>
                    <TileLayer attribution="&copy; OpenStreetMap contributors" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
                    {filteredLocations.map((loc) => (
                      <Marker
                        key={loc.id}
                        position={[loc.latitude, loc.longitude]}
                        eventHandlers={{
                          click: () => {
                            setLocationId(loc.id);
                            setSelectedSlot(null);
                          },
                        }}
                      >
                        <Popup>
                          <div className="text-xs">
                            <div className="font-bold">{loc.name}</div>
                            <div>{loc.address}</div>
                          </div>
                        </Popup>
                      </Marker>
                    ))}
                  </MapContainer>
                </div>
              ) : (
                <EmptyState title="Select a location" description="No parking locations available." />
              )}
            </Card>
          </div>

          {/* Entry/Exit Window + Floor/Zone/Category Filters */}
          <Card className="p-5">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Entry Date & Time</label>
                <Input type="datetime-local" value={entryLocal} onChange={(e) => { setEntryLocal(e.target.value); setSelectedSlot(null); }} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Expected Exit Date & Time</label>
                <Input type="datetime-local" value={exitLocal} onChange={(e) => { setExitLocal(e.target.value); setSelectedSlot(null); }} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Vehicle / Slot Category</label>
                <Select value={slotType} onChange={(e) => { setSlotType(e.target.value); setSelectedSlot(null); }}>
                  <option value="">All Categories</option>
                  {(categories?.slot_categories || []).map((c) => (
                    <option key={c.code} value={c.code}>{c.label}</option>
                  ))}
                </Select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Floor</label>
                <Select value={floorId} onChange={(e) => { setFloorId(e.target.value); setSelectedSlot(null); }}>
                  <option value="">All Floors</option>
                  {floors.map((f) => (
                    <option key={f.id} value={f.id}>{f.name}</option>
                  ))}
                </Select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Zone</label>
                <Select value={zoneId} onChange={(e) => { setZoneId(e.target.value); setSelectedSlot(null); }}>
                  <option value="">All Zones</option>
                  {zones.map((z) => (
                    <option key={z.id} value={z.id}>{z.name}</option>
                  ))}
                </Select>
              </div>
            </div>
            {!validWindow && (
              <p className="mt-2 text-xs text-rose-600">Exit date & time must be after entry date & time.</p>
            )}
          </Card>

          {/* Available Slots + Vehicle & Booking Summary */}
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="p-5 lg:col-span-2">
              <h2 className="mb-3 text-base font-semibold text-slate-900">
                Available Slots ({isFetching ? "..." : availableSlots.length})
              </h2>
              {availableSlots.length === 0 ? (
                <EmptyState title="No slots available" description="Try another time window, floor, zone, or category." />
              ) : (
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {availableSlots.map((slot) => {
                    const isSelected = selectedSlot?.id === slot.id;
                    return (
                      <button
                        key={slot.id}
                        onClick={() => setSelectedSlot(slot)}
                        className={`rounded-xl border p-3 text-left transition ${
                          isSelected
                            ? "border-blue-600 bg-blue-50 ring-2 ring-blue-200"
                            : "border-emerald-200 bg-emerald-50/40 hover:border-emerald-400"
                        }`}
                      >
                        <div className="font-mono text-sm font-bold text-slate-900">{slot.slot_number}</div>
                        <div className="mt-0.5 text-[10px] font-medium text-slate-500">{slot.slot_type.replace(/_/g, " ")}</div>
                        <div className="mt-1.5 text-xs font-semibold text-blue-700">BDT {slot.base_hourly_rate}/hr</div>
                      </button>
                    );
                  })}
                </div>
              )}
            </Card>

            <Card className="p-5 space-y-4">
              <h2 className="text-base font-semibold text-slate-900">Vehicle & Booking Summary</h2>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">Select Registered Vehicle</label>
                <Select value={selectedVehicleId || vehicles[0]?.id || ""} onChange={(e) => setSelectedVehicleId(e.target.value)}>
                  {vehicles.length === 0 && <option value="">No vehicles saved yet</option>}
                  {vehicles.map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.license_plate} ({v.vehicle_type})
                    </option>
                  ))}
                </Select>
              </div>

              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 space-y-2">
                <div className="flex items-center gap-1.5 text-xs font-medium text-slate-700">
                  <Car className="h-3.5 w-3.5 text-blue-600" />
                  Register New Vehicle
                </div>
                <Input placeholder="License Plate (e.g. DHK-GA-1234)" value={newPlate} onChange={(e) => setNewPlate(e.target.value)} />
                <Input placeholder="Make & Model (optional)" value={newMakeModel} onChange={(e) => setNewMakeModel(e.target.value)} />
                <Button
                  variant="outline"
                  size="sm"
                  className="w-full"
                  disabled={!newPlate.trim() || registerVehicleMut.isPending}
                  onClick={() => registerVehicleMut.mutate()}
                >
                  Save Vehicle
                </Button>
              </div>

              {selectedSlot ? (
                <div className="space-y-2 rounded-lg border border-blue-200 bg-blue-50/40 p-3 text-xs">
                  <div className="flex justify-between">
                    <span className="text-slate-600">Selected Slot</span>
                    <span className="font-mono font-bold text-slate-900">{selectedSlot.slot_number}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-600">Duration</span>
                    <span className="font-medium text-slate-900">{quote ? `${quote.duration_hours} hrs` : "..."}</span>
                  </div>
                  <div className="flex justify-between text-sm font-bold text-slate-900">
                    <span>Estimated Total</span>
                    <span>{quote ? `${quote.currency} ${quote.estimated_amount}` : "..."}</span>
                  </div>
                  <Button
                    className="mt-2 w-full"
                    disabled={!validWindow || holdMutation.isPending}
                    onClick={() => holdMutation.mutate()}
                  >
                    {holdMutation.isPending ? "Holding Slot..." : "Hold Slot & Proceed"}
                  </Button>
                </div>
              ) : (
                <p className="text-xs text-slate-500">Select an available slot on the left to review pricing and place a hold.</p>
              )}
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
